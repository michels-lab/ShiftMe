"""Convert a reviewed selection of backed-up art into native preview packs.

No image synthesis, approval, network, official catalog writes or live profile access.
Input is the explicit Living Worlds phase audit and its original ZIP backups.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import zipfile

from shiftme.core import PHASES, MAX_IMAGE
from shiftme.library import MAX_THEMES, MAX_TOTAL, safe_name
from tools import living_worlds as art
from tools.living_worlds_delivery import portable_archive, review_html
from tools.living_worlds_batch_verify import gallery_html, verify


def selection(audit, backups):
    audit = art.checked_path(audit)
    backups = art.checked_path(backups)
    audit_bytes = art.bounded(audit, 512 * 1024)
    obj = json.loads(audit_bytes, object_pairs_hook=art.unique_object)
    if not isinstance(obj, dict) or type(obj.get("schema")) is not int or obj["schema"] != 1:
        raise ValueError("Unsupported selection schema")
    rows = obj.get("worlds")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_THEMES:
        raise ValueError("Invalid world count")
    result = []
    seen_ids, seen_pixels = set(), set()
    total = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid world")
        name = safe_name(row["world"])
        ident = art.slug(re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"))
        if ident in seen_ids:
            raise ValueError("Duplicate world identity")
        seen_ids.add(ident)
        phases = row["phases"]
        if not isinstance(phases, dict) or set(phases) != set(PHASES):
            raise ValueError("Explicit six phase slots required: " + name)
        entries, images, missing = {}, {}, []
        for phase in PHASES:
            item = phases[phase]
            if not isinstance(item, dict):
                raise ValueError("Invalid phase selection")
            if item.get("status") == "missing_or_insufficient":
                if any(key in item for key in ("zip", "path", "sha256")):
                    raise ValueError("Missing phase carries selected bytes")
                missing.append(phase)
                continue
            if item.get("status") != "visual_candidate":
                raise ValueError("Unknown phase status")
            archive, member = item["zip"], item["path"]
            if (not isinstance(archive, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.zip", archive)
                    or not isinstance(member, str) or "\\" in member
                    or PurePosixPath(member).is_absolute()
                    or any(x in ("", ".", "..") for x in member.split("/"))):
                raise ValueError("Unsafe backup reference")
            path = art.checked_path(backups / archive)
            if not path.is_file() or path.stat().st_size > MAX_TOTAL:
                raise ValueError("Missing or oversized backup")
            with zipfile.ZipFile(path) as z:
                matches = [info for info in z.infolist() if info.filename == member]
                if len(matches) != 1:
                    raise ValueError("Missing or duplicate selected ZIP member")
                info = matches[0]
                if (not 1 <= info.file_size <= MAX_IMAGE or info.flag_bits & 1
                        or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise ValueError("Invalid selected image entry")
                data = z.read(info)
            meta = art.image_info(data)
            if meta["sha256"] != item["sha256"] or meta["dimensions"] != item["size"]:
                raise ValueError("Selected original changed: " + name + "/" + phase)
            if meta["pixel_sha256"] in seen_pixels:
                raise ValueError("Duplicate decoded image: " + name + "/" + phase)
            seen_pixels.add(meta["pixel_sha256"])
            total += len(data)
            if total > MAX_TOTAL:
                raise ValueError("Selection exceeds original byte limit")
            filename = phase + meta.pop("extension")
            entries[phase] = {**meta, "file": filename, "source_name": member}
            images[phase] = data
        if row.get("missing") != missing:
            raise ValueError("Missing list disagrees with selected phases: " + name)
        result.append((ident, name, entries, images, missing))
    count = sum(len(row[3]) for row in result)
    complete = sum(not row[4] for row in result)
    expected = {"world_count": len(result), "target": len(result) * len(PHASES),
                "candidate_count": count, "missing_count": len(result)*len(PHASES)-count,
                "complete_visual_candidates": complete}
    for key, value in expected.items():
        if type(obj.get(key)) is not int or obj[key] != value:
            raise ValueError("Audit count disagrees with selection: " + key)
    return result, expected, art.sha(audit_bytes)


DEFAULT_LOT_BYTES = 100 * 1024 * 1024


def distribution_lots(stage, records, lot_bytes=DEFAULT_LOT_BYTES):
    """Group complete native archives by payload size, never split a pack.

    A single pack larger than the target gets its own lot. Read back every
    member and hash it before the containing staging directory is published.
    """
    if type(lot_bytes) is not int or not 1 <= lot_bytes <= MAX_TOTAL:
        raise ValueError("Invalid lot payload size")
    packs = [r for r in records if "package" in r]
    if not packs:
        return []
    folder = stage / "lots"
    folder.mkdir()
    groups, current, size = [], [], 0
    for row in packs:
        item = row["package"]
        path = stage / item["file"]
        count = path.stat().st_size
        if current and size + count > lot_bytes:
            groups.append(current)
            current, size = [], 0
        current.append((row["id"], path, count, item["sha256"]))
        size += count
    if current:
        groups.append(current)
    lots = []
    for index, group in enumerate(groups, 1):
        filename = f"living-worlds-preview-{index:02d}.zip"
        output = folder / filename
        expected = {world + ".shiftme": (count, digest)
                    for world, _, count, digest in group}
        with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_STORED) as archive:
            for world, path, _, _ in group:
                archive.write(path, world + ".shiftme")
        with zipfile.ZipFile(output) as archive:
            infos = archive.infolist()
            if len(infos) != len(expected) or {i.filename for i in infos} != set(expected):
                raise ValueError("Distribution ZIP inventory mismatch")
            for info in infos:
                count, digest = expected[info.filename]
                actual = hashlib.sha256()
                with archive.open(info) as handle:
                    while chunk := handle.read(1024 * 1024):
                        actual.update(chunk)
                if info.file_size != count or actual.hexdigest() != digest:
                    raise ValueError("Distribution ZIP readback mismatch")
        lots.append({"file": "lots/" + filename, "sha256": art.sha_file(output),
                     "bytes": output.stat().st_size,
                     "worlds": [world for world, _, _, _ in group]})
    return lots


def build(audit, backups, destination, *, lot_bytes=DEFAULT_LOT_BYTES):
    rows, counts, audit_sha = selection(audit, backups)
    destination = art.checked_path(destination)
    with art.new_directory(destination) as stage:
        records = []
        for ident, name, entries, images, missing in rows:
            record = {"id": ident, "name": name, "missing": missing, "images": entries}
            if not missing:
                folder = stage / ident
                folder.mkdir()
                originals = folder / "originals"
                originals.mkdir()
                for phase, data in images.items():
                    (originals / entries[phase]["file"]).write_bytes(data)
                manifest = {"world": ident, "revision": "review", "images": entries}
                (folder / "review.html").write_text(review_html(manifest), encoding="utf-8")
                package = portable_archive(folder / (ident + ".shiftme"), name, images)
                record["package"] = {"file": ident + "/" + package.name,
                                     "sha256": art.sha_file(package), "automation": False}
            records.append(record)
        lots = distribution_lots(stage, records, lot_bytes)
        manifest = {
            "schema": 1, "status": "preview_only_not_official", "audit_sha256": audit_sha,
            **counts, "worlds": records, "distribution_lots": lots}
        raw = art.json_bytes(manifest)
        (stage / "manifest.json").write_bytes(raw)
        (stage / "index.html").write_text(gallery_html(manifest), encoding="utf-8")
        verify(stage, expected_manifest_sha=art.sha(raw))
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("backups", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--max-lot-mib", type=int, default=100,
                        help="Target ZIP payload size; a larger single pack remains intact")
    args = parser.parse_args(argv)
    try:
        destination = build(args.audit, args.backups, args.destination,
                            lot_bytes=args.max_lot_mib * 1024 * 1024)
        print("PREVIEW_ONLY", destination)
        print("MANIFEST_SHA256", art.sha_file(destination / "manifest.json"))
        return 0
    except (ValueError, OSError, TypeError, KeyError, zipfile.BadZipFile) as exc:
        print("BATCH_BLOCKED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
