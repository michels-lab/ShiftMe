"""Restore exact intake originals and bridge explicit selections to preview delivery.

No auto-selection, image synthesis, approval, official catalog or profile mutation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

from shiftme.core import PHASES, MAX_IMAGE
from shiftme.library import MAX_TOTAL, MAX_THEMES
from tools import living_worlds as art
from tools.living_worlds_batch import selection, build

SCHEMA = "shiftme-artwork-intake-receipt-v1"
CANDIDATES = {"candidate_unreviewed", "alternative_unreviewed"}
STATUSES = CANDIDATES | {"rejected_collage"}
SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,126}")
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def relative(value):
    if not isinstance(value, str) or len(value) > 512:
        raise ValueError("Invalid intake path")
    parts = value.split("/")
    if any(not SEGMENT.fullmatch(p) or p.endswith(".") or p.split(".")[0].upper() in RESERVED for p in parts):
        raise ValueError("Unsafe intake path: " + value)
    return value


def blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def check(data, record):
    if (type(record["bytes"]) is not int or not 1 <= record["bytes"] <= MAX_IMAGE
            or len(data) != record["bytes"] or art.sha(data) != record["sha256"]
            or blob_sha(data) != record["git_blob_sha"]):
        raise ValueError("Original size, SHA-256 or Git blob mismatch")
    return data


def restore_record(root, record, seen_storage):
    path = relative(record["path"])
    if not path.lower().endswith(".png") or record["status"] not in STATUSES:
        raise ValueError("Unsupported original or status")
    storage = record["storage"]

    def read(ref):
        name = relative(ref["path"])
        if name.casefold() in seen_storage:
            raise ValueError("Duplicate storage path: " + name)
        seen_storage.add(name.casefold())
        return check(art.bounded(root / name), ref)

    if storage["kind"] == "standalone_png":
        if relative(storage["path"]) != path:
            raise ValueError("Standalone path mismatch")
        data = read(record)
    elif storage["kind"] == "ordered_raw_parts":
        parts = storage["parts"]
        if not isinstance(parts, list) or not 2 <= len(parts) <= 64:
            raise ValueError("Invalid raw part count")
        if (any(type(p["bytes"]) is not int or p["bytes"] <= 0 for p in parts)
                or sum(p["bytes"] for p in parts) != record["bytes"]
                or record["bytes"] > MAX_IMAGE):
            raise ValueError("Invalid reconstructed byte size")
        data = b"".join(read(part) for part in parts)
        check(data, record)
    else:
        raise ValueError("Unknown intake storage")
    info = art.image_info(data)
    if info["extension"] != ".png" or info["dimensions"] != record["dimensions"]:
        raise ValueError("PNG native dimensions do not match receipt")
    return path, data, info


def load_json(path, limit):
    raw = art.bounded(path, limit)
    return json.loads(raw, object_pairs_hook=art.unique_object), art.sha(raw)


def bridge(intake_root, plan_path, destination):
    """Publish verified backup ZIPs, explicit audit, and native preview delivery atomically."""
    root = art.checked_path(intake_root)
    destination = art.checked_path(destination)
    if destination.resolve().is_relative_to(root.resolve()):
        raise ValueError("Destination must be outside the intake")
    plan, plan_sha = load_json(plan_path, 512 * 1024)
    if type(plan.get("schema")) is not int or plan["schema"] != 1:
        raise ValueError("Unsupported intake selection plan")
    batches, worlds = plan["batches"], plan["worlds"]
    if not isinstance(batches, dict) or not 1 <= len(batches) <= 64:
        raise ValueError("Select 1–64 intake receipts")
    if not isinstance(worlds, list) or not 1 <= len(worlds) <= MAX_THEMES:
        raise ValueError("Invalid world count")
    records, receipts, total = {}, [], 0
    with art.new_directory(destination) as stage:
        backups = stage / "backups"
        backups.mkdir()
        for batch, expected in batches.items():
            art.slug(batch)
            directory = art.checked_path(root / batch)
            manifest, digest = load_json(directory / "manifest.json", 512 * 1024)
            if digest != expected or manifest["schema"] != SCHEMA:
                raise ValueError("Intake receipt mismatch: " + batch)
            if not art.COMMIT.fullmatch(manifest["original_byte_commit"]):
                raise ValueError("Invalid original commit reference")
            files = manifest["files"]
            if not isinstance(files, list) or not 1 <= len(files) <= 512:
                raise ValueError("Invalid intake file count")
            archive = batch + ".zip"
            seen, storage = set(), set()
            with zipfile.ZipFile(backups / archive, "x", compression=zipfile.ZIP_STORED) as out:
                for record in files:
                    if type(record["bytes"]) is not int or not 1 <= record["bytes"] <= MAX_IMAGE:
                        raise ValueError("Invalid original size")
                    total += record["bytes"]
                    if total > MAX_TOTAL:
                        raise ValueError("Intake exceeds aggregate original limit")
                    path, data, info = restore_record(directory, record, storage)
                    if path.casefold() in seen:
                        raise ValueError("Duplicate original path")
                    seen.add(path.casefold())
                    out.writestr(path, data)
                    records[(batch, path)] = (record["status"], info)
            # Verify every original including rejected material, not only selected phases.
            with zipfile.ZipFile(backups / archive) as check_zip:
                if len(check_zip.infolist()) != len(files):
                    raise ValueError("Restored ZIP inventory mismatch")
                for record in files:
                    check(check_zip.read(record["path"]), record)
            receipts.append({"batch": batch, "manifest_sha256": digest,
                             "original_byte_commit": manifest["original_byte_commit"],
                             "archive": archive, "archive_sha256": art.sha_file(backups / archive),
                             "original_count": len(files)})
        rows = []
        for world in worlds:
            phases = world["phases"]
            if not isinstance(phases, dict) or set(phases) != set(PHASES):
                raise ValueError("Explicit six phase slots required")
            slots = {}
            for phase in PHASES:
                ref = phases[phase]
                if ref is None:
                    slots[phase] = {"status": "missing_or_insufficient"}
                    continue
                if not isinstance(ref, dict) or set(ref) != {"batch", "path"}:
                    raise ValueError("Explicit batch and original path required")
                batch, path = ref["batch"], relative(ref["path"])
                status, info = records[(batch, path)]
                if status not in CANDIDATES:
                    raise ValueError("Rejected original cannot become a visual candidate")
                slots[phase] = {"status": "visual_candidate", "zip": batch + ".zip",
                                "path": path, "sha256": info["sha256"], "size": info["dimensions"]}
            rows.append({"world": world["world"], "phases": slots,
                         "missing": [p for p in PHASES if slots[p]["status"] == "missing_or_insufficient"]})
        missing = sum(len(row["missing"]) for row in rows)
        audit = {"schema": 1, "worlds": rows, "world_count": len(rows),
                 "target": len(rows) * len(PHASES), "missing_count": missing,
                 "candidate_count": len(rows) * len(PHASES) - missing,
                 "complete_visual_candidates": sum(not row["missing"] for row in rows)}
        path = stage / "audit.json"
        path.write_bytes(art.json_bytes(audit))
        _, counts, digest = selection(path, backups)
        delivery = build(path, backups, stage / "delivery")
        (stage / "receipt.json").write_bytes(art.json_bytes({
            "schema": 1, "status": "preview_only_not_official", "plan_sha256": plan_sha,
            "audit_sha256": digest, "delivery_manifest_sha256": art.sha_file(delivery / "manifest.json"),
            "intakes": receipts, "restored_originals": len(records), **counts}))
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intake_root", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args(argv)
    try:
        path = bridge(args.intake_root, args.plan, args.destination)
        print("INTAKE_PREVIEW_ONLY", path)
        print("RECEIPT_SHA256", art.sha_file(path / "receipt.json"))
        return 0
    except (ValueError, OSError, TypeError, KeyError, AttributeError, zipfile.BadZipFile) as exc:
        print("INTAKE_BRIDGE_BLOCKED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
