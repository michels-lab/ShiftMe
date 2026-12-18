"""Build the optional personal pack payload from selected, preserved originals."""
import argparse
import json
from pathlib import Path

from shiftme.core import PHASES
from shiftme.library import MAX_THEMES, safe_name
from shiftme.personal_worlds import STATUS, inspect_included, receipt
from tools import living_worlds as art
from tools.living_worlds_delivery import portable_archive

ROOT = Path(__file__).resolve().parents[1]
SELECTION = "artwork-source/personal-preview-selection.json"


def build(repo, destination):
    repo = art.checked_path(repo)
    selection = art.bounded(repo / SELECTION, 128 * 1024)
    data = json.loads(selection, object_pairs_hook=art.unique_object)
    if (not isinstance(data, dict) or set(data) != {"schema", "status", "worlds"}
            or type(data["schema"]) is not int or data["schema"] != 1 or data["status"] != STATUS
            or not isinstance(data["worlds"], list) or not 1 <= len(data["worlds"]) <= MAX_THEMES):
        raise ValueError("Invalid personal-world selection")
    unique_ids, names, pixels, rows = set(), set(), set(), []
    with art.new_directory(destination) as stage:
        for row in data["worlds"]:
            if not isinstance(row, dict) or set(row) != {"id", "name", "revision", "manifest_sha256"}:
                raise ValueError("Invalid selected world")
            ident, name, revision = art.slug(row["id"]), safe_name(row["name"]), art.slug(row["revision"])
            if ident in unique_ids or name.casefold() in names:
                raise ValueError("Duplicate personal world")
            unique_ids.add(ident)
            names.add(name.casefold())
            manifest, snapshot = art.verify_directory(art.original_dir(repo, ident, revision), ident, revision)
            if art.sha(snapshot["manifest.json"]) != row["manifest_sha256"]:
                raise ValueError("Selected original revision manifest changed: " + ident)
            images = {}
            for phase in PHASES:
                entry = manifest["images"][phase]
                if entry["pixel_sha256"] in pixels:
                    raise ValueError("Duplicate selected pixels: " + ident + "/" + phase)
                pixels.add(entry["pixel_sha256"])
                images[phase] = snapshot[entry["file"]]
            path = stage / (ident + ".shiftme")
            portable_archive(path, name, images)
            rows.append(dict(file=path.name, name=name, sha256=art.sha_file(path),
                             phases={p: art.sha(images[p]) for p in PHASES}))
        (stage / "manifest.json").write_bytes(art.json_bytes(dict(
            schema=1, status=STATUS, selection_sha256=art.sha(selection), packs=rows)))
        inspect_included(stage)
    return len(rows)


def verify_packaged(source, bundle):
    """Verify packaged receipt and exact file bytes against build payload."""
    source, packaged = Path(source), Path(bundle) / "_internal" / "personal-worlds"
    rows = receipt(source)
    if receipt(packaged) != rows or (source/"manifest.json").read_bytes() != (packaged/"manifest.json").read_bytes():
        raise ValueError("Personal world package receipt changed")
    for row in rows:
        name = row["file"]
        if art.sha_file(source/name) != row["sha256"] or art.sha_file(packaged/name) != row["sha256"]:
            raise ValueError("Personal world package changed: " + name)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "personal-worlds")
    parser.add_argument("--verify-bundle", type=Path)
    args = parser.parse_args()
    if args.verify_bundle:
        n = verify_packaged(args.output, args.verify_bundle)
    else:
        n = build(args.repo, args.output)
    print("PERSONAL_WORLDS_VERIFIED", n, "collections; not official artwork")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
