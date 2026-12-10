"""Living Worlds authoring pipeline: preserve, verify and prepare six original frames.

This is a maintainer tool, not a runtime downloader or automatic approval system.
All commands are non-destructive; no user profile is opened.
Run from the ShiftMe checkout: python -m tools.living_worlds --help
"""
import argparse
from contextlib import contextmanager
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from PIL import Image
from shiftme.core import PHASES, MAX_IMAGE
from shiftme.library import MAX_PIXELS, MAX_SIDE, safe_name

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
EXTENSIONS = {"PNG": ".png", "JPEG": ".jpg"}
MANIFEST_LIMIT = 128 * 1024


def slug(value):
    if not isinstance(value, str) or not SLUG.fullmatch(value):
        raise ValueError("Use a lowercase world/revision slug of 1–48 characters")
    return value


def text_field(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError("Missing or invalid provenance/approval/description")
    return value.strip()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            result.update(chunk)
    return result.hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate manifest key: " + key)
        result[key] = value
    return result


def checked_path(path):
    path = Path(path).absolute()
    for part in (path, *path.parents):
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            raise ValueError("Symlink or junction not allowed: " + str(part))
    return path


def bounded(path, limit=MAX_IMAGE):
    path = checked_path(path)
    if not path.is_file():
        raise ValueError("Missing regular file: " + str(path))
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("Empty or oversized input: " + str(path))
    return data


def image_info(data):
    try:
        with Image.open(BytesIO(data), formats=list(EXTENSIONS)) as image:
            width, height = image.size
            if not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE and width * height <= MAX_PIXELS):
                raise ValueError("Image exceeds supported decode bounds")
            if getattr(image, "n_frames", 1) != 1 or image.format not in EXTENSIONS:
                raise ValueError("Use a single native JPEG or PNG frame")
            # Catalog checks the native dimensions; reject implicit rotation.
            if image.getexif().get(274, 1) != 1:
                raise ValueError("Noncanonical EXIF orientation; preserve original separately")
            image.load()
            return {
                "extension": EXTENSIONS[image.format],
                "dimensions": [width, height],
                "sha256": sha(data),
                "bytes": len(data),
                "pixel_sha256": sha(image.convert("RGB").tobytes()),
            }
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Unreadable original") from exc


def original_dir(repo, world, revision):
    return checked_path(Path(repo) / "artwork-source" / slug(world) / slug(revision))


@contextmanager
def new_directory(destination):
    """Publish a complete new directory, never overwrite an existing revision."""
    destination = checked_path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(str(destination))
    lock = destination.parent / ("." + destination.name + ".authoring.lock")
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    stage = None
    try:
        os.close(fd)
        if destination.exists():
            raise FileExistsError(str(destination))
        stage = Path(tempfile.mkdtemp(prefix=".world-", dir=destination.parent))
        yield stage
        if destination.exists():
            raise FileExistsError(str(destination))
        stage.rename(destination)
    finally:
        if stage is not None and stage.exists():
            shutil.rmtree(stage)
        lock.unlink()


def capture(repo, world, revision, source, provenance):
    """Preserve every exact original, even if not suitable for production."""
    destination = original_dir(repo, world, revision)
    source = checked_path(source)
    provenance = text_field(provenance, 2000)
    if not source.is_dir():
        raise ValueError("Source must contain the six named original images")
    entries = {}
    with new_directory(destination) as stage:
        for phase in PHASES:
            matches = [p for p in source.iterdir()
                       if p.stem == phase and p.suffix.lower() in (".png", ".jpg", ".jpeg")]
            if len(matches) != 1:
                raise ValueError("Exactly one original required for " + phase)
            path = matches[0]
            data = bounded(path)
            info = image_info(data)
            filename = phase + info.pop("extension")
            (stage / filename).write_bytes(data)
            entries[phase] = {**info, "file": filename, "source_name": path.name}
        manifest = {"schema": 1, "world": world, "revision": revision,
                    "provenance": provenance, "images": entries}
        (stage / "manifest.json").write_bytes(json_bytes(manifest))
        verify_directory(stage, world, revision)
    return destination


def verify_directory(directory, world, revision):
    """Verify the full byte inventory, dimensions and decoded pixel identity."""
    directory = checked_path(directory)
    manifest_data = bounded(directory / "manifest.json", MANIFEST_LIMIT)
    manifest = json.loads(manifest_data, object_pairs_hook=unique_object)
    if (not isinstance(manifest, dict) or set(manifest) != {"schema", "world", "revision", "provenance", "images"}
            or type(manifest["schema"]) is not int or manifest["schema"] != 1
            or manifest["world"] != slug(world) or manifest["revision"] != slug(revision)
            or not isinstance(manifest["images"], dict) or set(manifest["images"]) != set(PHASES)):
        raise ValueError("Invalid original revision manifest")
    text_field(manifest["provenance"], 2000)
    snapshot = {"manifest.json": manifest_data}
    for phase in PHASES:
        entry = manifest["images"][phase]
        if not isinstance(entry, dict) or set(entry) != {"file", "source_name", "dimensions", "sha256", "bytes", "pixel_sha256"}:
            raise ValueError("Invalid phase manifest: " + phase)
        filename = entry["file"]
        if filename not in (phase + ".png", phase + ".jpg"):
            raise ValueError("Unsafe phase path")
        text_field(entry["source_name"], 255)
        data = bounded(directory / filename)
        info = image_info(data)
        if (filename != phase + info.pop("extension")
                or any(entry[k] != v for k, v in info.items())
                or type(entry["bytes"]) is not int
                or not all(type(x) is int for x in entry["dimensions"])):
            raise ValueError("Original changed or invalid manifest: " + phase)
        snapshot[filename] = data
    if set(p.name for p in directory.iterdir()) != set(snapshot):
        raise ValueError("Unexpected file in revision; preserve it outside the six-frame revision")
    return manifest, snapshot


def git(repo, *args, limit=None):
    # All git arguments are passed directly, never interpreted by a shell.
    result = subprocess.run(["git", "-C", str(repo), *args], check=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    if limit is not None and len(result.stdout) > limit:
        raise ValueError("Git object exceeds supported bounds")
    return result.stdout


def remote_snapshot(repo, world, revision, snapshot, remote, branch):
    """Fetch a real remote branch and compare every original, not only hashes or LFS pointers."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", remote):
        raise ValueError("Specify a configured Git remote name")
    if not branch or branch.startswith("-") or branch.startswith("refs/"):
        raise ValueError("Specify a branch name, not an option or full ref")
    git(repo, "check-ref-format", "refs/heads/" + branch)
    git(repo, "remote", "get-url", remote)
    # A fresh fetch is required. A cached tracking ref alone is not proof.
    ref = "refs/heads/" + branch
    git(repo, "fetch", "--no-tags", remote, ref)
    commit = git(repo, "rev-parse", "--verify", "FETCH_HEAD^{commit}").decode("ascii").strip()
    advertised = git(repo, "ls-remote", "--exit-code", remote, ref).decode("ascii").strip().splitlines()
    if (not COMMIT.fullmatch(commit) or advertised != [commit + "\t" + ref]):
        raise ValueError("Remote branch moved or fetched commit does not match; retry verification")
    prefix = "artwork-source/" + slug(world) + "/" + slug(revision) + "/"
    listing = git(repo, "ls-tree", "-r", "-z", commit, "--", prefix)
    actual = {}
    for record in listing.split(b"\0"):
        if not record:
            continue
        meta, path = record.split(b"\t", 1)
        mode, kind, oid = meta.decode("ascii").split()
        name = path.decode("utf-8")
        if not name.startswith(prefix) or mode not in ("100644", "100755") or kind != "blob":
            raise ValueError("Remote revision contains unsafe entry")
        actual[name[len(prefix):]] = oid
    if set(actual) != set(snapshot):
        raise ValueError("Remote revision inventory does not match local originals")
    for filename, expected in snapshot.items():
        oid = actual[filename]
        size = int(git(repo, "cat-file", "-s", oid))
        if size != len(expected):
            raise ValueError("Remote bytes differ (or LFS pointer): " + filename)
        data = git(repo, "cat-file", "blob", oid, limit=len(expected))
        if data != expected:
            raise ValueError("Remote bytes differ: " + filename)
    return commit


def production_entry(manifest, name, description):
    name = safe_name(name)
    description = text_field(description, 240)
    rows = [manifest["images"][p] for p in PHASES]
    dimensions = rows[0]["dimensions"]
    w, h = dimensions
    if not (1920 <= w <= 4096 and 1080 <= h <= 4096 and w * 9 == h * 16):
        raise ValueError("Production requires native 16:9, at least 1920×1080; never upscale a draft")
    if any(row["dimensions"] != dimensions for row in rows):
        raise ValueError("All six native frame dimensions must agree")
    if len({row["sha256"] for row in rows}) != 6 or len({row["pixel_sha256"] for row in rows}) != 6:
        raise ValueError("Six distinct original and decoded pixel identities required")
    return {"id": manifest["world"], "name": name, "description": description,
            "dimensions": dimensions,
            "images": {p: {"file": manifest["images"][p]["file"],
                           "sha256": manifest["images"][p]["sha256"]} for p in PHASES}}


def isolated_destination(repo, world, revision, destination):
    destination = checked_path(destination)
    original = original_dir(repo, world, revision).resolve()
    if destination.resolve().is_relative_to(original):
        raise ValueError("Production staging cannot modify the original revision")
    return destination


def review(repo, world, revision, destination):
    """Create an offline viewer with exact independent concept originals."""
    from tools.living_worlds_delivery import review_html
    manifest, snapshot = verify_directory(original_dir(repo, world, revision), world, revision)
    destination = isolated_destination(repo, world, revision, destination)
    with new_directory(destination) as stage:
        originals = stage / "originals"
        originals.mkdir()
        for filename, data in snapshot.items():
            (originals / filename).write_bytes(data)
        verify_directory(originals, world, revision)
        (stage / "review.html").write_text(review_html(manifest), encoding="utf-8")
    return destination


def prepare(repo, world, revision, destination, remote, branch, name, description, approval):
    """Prepare isolated production bytes + exact catalog row, never auto-edit live catalog."""
    approval = text_field(approval, 2000)
    manifest, snapshot = verify_directory(original_dir(repo, world, revision), world, revision)
    entry = production_entry(manifest, name, description)
    commit = remote_snapshot(repo, world, revision, snapshot, remote, branch)
    from tools.living_worlds_delivery import portable_archive, review_html
    destination = isolated_destination(repo, world, revision, destination)
    with new_directory(destination) as stage:
        pack = stage / "branding" / "wallpaper-packs" / world
        pack.mkdir(parents=True)
        for phase in PHASES:
            filename = entry["images"][phase]["file"]
            (pack / filename).write_bytes(snapshot[filename])
        (stage / "catalog-entry.json").write_bytes(json_bytes(entry))
        # The native archive is a usable independent product deliverable.
        # It contains the exact six originals and is intentionally paused.
        archive = portable_archive(stage / (world + ".shiftme"), name,
                                   {p: snapshot[entry["images"][p]["file"]] for p in PHASES})
        (stage / "review.html").write_text(review_html(manifest,
            prefix="branding/wallpaper-packs/" + world + "/", production=True), encoding="utf-8")
        (stage / "production-receipt.json").write_bytes(json_bytes({
            "schema": 1, "world": world, "revision": revision,
            "remote": remote, "branch": branch, "verified_commit": commit,
            "original_manifest_sha256": sha(snapshot["manifest.json"]),
            "approval_reference": approval,
            "catalog_entry_sha256": sha(json_bytes(entry)),
            "portable_archive": {"file": archive.name, "sha256": sha_file(archive),
                                 "automation": False},
            "note": "Owner visual/rights approval must be independently verified; staging is not a release.",
        }))
    return destination


def require_shiftme_remote(repo, remote):
    """CLI production evidence must target ShiftMe itself, not a local mirror or other app."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", remote):
        raise ValueError("Invalid configured Git remote name")
    url = git(repo, "remote", "get-url", remote).decode("utf-8").strip().lower()
    allowed = {"https://github.com/michels-lab/shiftme", "git@github.com:michels-lab/shiftme",
               "ssh://git@github.com/michels-lab/shiftme"}
    if url.removesuffix(".git") not in allowed:
        raise ValueError("Production verification requires the canonical michels-lab/ShiftMe GitHub remote")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("capture", "verify", "review", "prepare"):
        command = sub.add_parser(action)
        command.add_argument("world")
        command.add_argument("revision")
        if action == "capture":
            command.add_argument("source", type=Path)
            command.add_argument("--provenance", required=True)
        if action in ("verify", "prepare"):
            command.add_argument("--remote", default="origin")
            command.add_argument("--branch", default="main")
        if action in ("review", "prepare"):
            command.add_argument("destination", type=Path)
        if action == "prepare":
            command.add_argument("--name", required=True)
            command.add_argument("--description", required=True)
            command.add_argument("--approval", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action in ("verify", "prepare"):
            require_shiftme_remote(args.repo, args.remote)
        if args.action == "capture":
            output = capture(args.repo, args.world, args.revision, args.source, args.provenance)
            print("LOCAL_ORIGINALS_PRESERVED", output)
        elif args.action == "verify":
            manifest, snapshot = verify_directory(original_dir(args.repo, args.world, args.revision), args.world, args.revision)
            commit = remote_snapshot(args.repo, args.world, args.revision, snapshot, args.remote, args.branch)
            print("REMOTE_ORIGINAL_BYTES_VERIFIED", commit, sha(snapshot["manifest.json"]))
        elif args.action == "review":
            output = review(args.repo, args.world, args.revision, args.destination)
            print("ORIGINALS_REVIEW_READY_NOT_APPROVED", output)
        else:
            output = prepare(args.repo, args.world, args.revision, args.destination, args.remote, args.branch,
                             args.name, args.description, args.approval)
            print("PRODUCTION_STAGED_NOT_PUBLISHED", output)
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print("LIVING_WORLDS_BLOCKED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
