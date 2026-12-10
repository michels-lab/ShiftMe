"""Fail-closed publication gate for the curated official wallpaper catalog.

The gate binds actual packaged image bytes to preserved source originals and a
human-reviewed approval record. It cannot judge artistic merit, prove native
capture provenance, or independently authenticate a human approval reference.
"""
import argparse
import json
from pathlib import Path

from tools.living_worlds import (bounded, checked_path, json_bytes, original_dir,
    production_entry, sha, slug, text_field, unique_object, verify_directory,
    MANIFEST_LIMIT, COMMIT)

REVIEW_CRITERIA = frozenset({
    "photorealistic_cinematic", "natural_lighting", "fixed_camera_geometry",
    "six_distinct_phases", "native_resolution", "rights_and_provenance",
})
APPROVAL_KEYS = {"schema", "world", "revision", "decision", "owner_approval_reference",
                 "original_manifest_sha256", "catalog_entry_sha256", "source_commit", "review"}


def read_object(path):
    return json.loads(bounded(path, MANIFEST_LIMIT), object_pairs_hook=unique_object)


def verify_catalog(repo):
    repo = checked_path(repo)
    root = checked_path(repo / "branding" / "wallpaper-packs")
    if not root.exists():
        # Historical app versions had no official art catalog at all.
        return ()
    if not root.is_dir():
        raise ValueError("Wallpaper catalog must be a directory")
    catalog = read_object(root / "catalog.json")
    if (not isinstance(catalog, dict) or set(catalog) != {"schema", "packs"}
            or type(catalog["schema"]) is not int or catalog["schema"] != 1
            or not isinstance(catalog["packs"], list) or len(catalog["packs"]) > 32):
        raise ValueError("Invalid official catalog")
    verified = []
    seen = set()
    for row in catalog["packs"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid catalog entry")
        world = slug(row.get("id"))
        if world in seen:
            raise ValueError("Duplicate catalog world: " + world)
        seen.add(world)
        approval = read_object(repo / "artwork-approvals" / (world + ".json"))
        if (not isinstance(approval, dict) or set(approval) != APPROVAL_KEYS
                or type(approval["schema"]) is not int or approval["schema"] != 1
                or approval["world"] != world or approval["decision"] != "approved"):
            raise ValueError("Official art requires an approved review record: " + world)
        reference = text_field(approval["owner_approval_reference"], 2000)
        if reference.casefold() in {"pending", "draft", "tbd", "todo", "placeholder", "unapproved"}:
            raise ValueError("Explicit owner approval reference required: " + world)
        if not isinstance(approval["source_commit"], str) or not COMMIT.fullmatch(approval["source_commit"]):
            raise ValueError("Missing original-source commit: " + world)
        review = approval["review"]
        if (not isinstance(review, dict) or set(review) != REVIEW_CRITERIA
                or any(value is not True for value in review.values())):
            raise ValueError("Incomplete or failed visual/rights review: " + world)
        revision = slug(approval["revision"])
        manifest, snapshot = verify_directory(original_dir(repo, world, revision), world, revision)
        if sha(snapshot["manifest.json"]) != approval["original_manifest_sha256"]:
            raise ValueError("Approved original revision changed: " + world)
        expected = production_entry(manifest, row.get("name"), row.get("description"))
        if row != expected or sha(json_bytes(expected)) != approval["catalog_entry_sha256"]:
            raise ValueError("Approved catalog entry changed: " + world)
        pack = checked_path(root / world)
        names = {entry["file"] for entry in expected["images"].values()}
        if not pack.is_dir() or {p.name for p in pack.iterdir()} != names:
            raise ValueError("Official package inventory differs: " + world)
        for filename in names:
            if bounded(pack / filename) != snapshot[filename]:
                raise ValueError("Packaged image differs from preserved original: " + world + "/" + filename)
        verified.append(world)
    if {p.name for p in root.iterdir()} != {"catalog.json", *seen}:
        raise ValueError("Unlisted asset or draft under official wallpaper directory")
    return tuple(verified)


def verify_packaged_catalog(repo, bundle):
    """Compare the actual PyInstaller payload against the accepted source tree."""
    worlds = verify_catalog(repo)
    source = checked_path(Path(repo) / "branding" / "wallpaper-packs")
    packaged = checked_path(Path(bundle) / "_internal" / "branding" / "wallpaper-packs")
    if not source.exists():
        if packaged.exists():
            raise ValueError("Unexpected packaged wallpaper catalog")
        return worlds
    expected = {"catalog.json"}
    for world in worlds:
        expected.update(world + "/" + p.name for p in (source/world).iterdir())
    if not packaged.is_dir():
        raise ValueError("Missing packaged wallpaper catalog")
    actual = set()
    for path in packaged.rglob("*"):
        checked_path(path)
        if path.is_dir():
            if path.parent != packaged or path.name not in worlds:
                raise ValueError("Unexpected packaged wallpaper directory")
        elif path.is_file():
            actual.add(path.relative_to(packaged).as_posix())
        else:
            raise ValueError("Unsupported packaged wallpaper entry")
    if actual != expected:
        raise ValueError("Packaged wallpaper inventory differs from source")
    for name in expected:
        limit = MANIFEST_LIMIT if name == "catalog.json" else None
        args = (limit,) if limit is not None else ()
        if bounded(packaged/name, *args) != bounded(source/name, *args):
            raise ValueError("Packaged wallpaper differs from source: " + name)
    return worlds


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--bundle", type=Path)
    args = parser.parse_args(argv)
    try:
        worlds = verify_packaged_catalog(args.repo, args.bundle) if args.bundle is not None else verify_catalog(args.repo)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print("OFFICIAL_ART_BLOCKED:", exc)
        return 1
    print("OFFICIAL_ART_BYTES_AND_REVIEW_RECORD_PASS", len(worlds), ",".join(worlds))
    if not worlds:
        print("No official artwork; empty catalog is intentional.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
