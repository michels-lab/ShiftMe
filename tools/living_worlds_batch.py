"""Convert a reviewed selection of backed-up art into native preview packs.

No image synthesis, approval, network, official catalog writes or live profile access.
Input is the explicit Living Worlds phase audit and its original ZIP backups.
"""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import zipfile

from shiftme.core import PHASES, MAX_IMAGE
from shiftme.library import MAX_THEMES, MAX_TOTAL, safe_name
from tools import living_worlds as art
from tools.living_worlds_delivery import portable_archive, review_html


def selection(audit, backups):
    audit = art.checked_path(audit)
    backups = art.checked_path(backups)
    obj = json.loads(art.bounded(audit, 512 * 1024), object_pairs_hook=art.unique_object)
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
    return result, expected, art.sha_file(audit)


def build(audit, backups, destination):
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
        (stage / "manifest.json").write_bytes(art.json_bytes({
            "schema": 1, "status": "preview_only_not_official", "audit_sha256": audit_sha,
            **counts, "worlds": records}))
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("backups", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args(argv)
    try:
        print("PREVIEW_ONLY", build(args.audit, args.backups, args.destination))
        return 0
    except (ValueError, OSError, TypeError, KeyError, zipfile.BadZipFile) as exc:
        print("BATCH_BLOCKED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
