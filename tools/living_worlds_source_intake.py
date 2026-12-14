"""Capture explicitly selected phase folders into a verified portable preview delivery.

No guesses about phase assignment, no generation, approval or remote-backup claims.
Input folders and original bytes are read-only; the entire output is staged.
"""
import argparse
import json
from pathlib import Path
import re
import zipfile

from shiftme.core import PHASES
from shiftme.library import MAX_THEMES, MAX_TOTAL, safe_name
from tools import living_worlds as art
from tools.living_worlds_batch import build, selection, DEFAULT_LOT_BYTES
from tools.living_worlds_batch_verify import verify

BACKUP = "selected-originals.zip"
RECEIPT_LIMIT = 128 * 1024


def intake(source, destination, *, provenance, lot_bytes=DEFAULT_LOT_BYTES):
    source = art.checked_path(source)
    destination = art.checked_path(destination)
    provenance = art.text_field(provenance, 2000)
    if not source.is_dir():
        raise ValueError("Source must be a directory of explicitly selected world folders")
    if destination.resolve().is_relative_to(source.resolve()):
        raise ValueError("Output cannot be inside the source")
    folders = sorted(source.iterdir(), key=lambda p: p.name.casefold())
    if not 1 <= len(folders) <= MAX_THEMES:
        raise ValueError("Invalid world folder count")
    rows, seen, pixels = [], set(), set()
    total = 0
    with art.new_directory(destination) as stage:
        backup = stage / BACKUP
        with zipfile.ZipFile(backup, "x", compression=zipfile.ZIP_STORED) as archive:
            for folder in folders:
                folder = art.checked_path(folder)
                if not folder.is_dir():
                    raise ValueError("Only world folders are allowed in the source root")
                name = safe_name(folder.name)
                ident = art.slug(re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"))
                if ident in seen:
                    raise ValueError("Duplicate world identity: " + ident)
                seen.add(ident)
                candidates = {}
                for path in sorted(folder.iterdir(), key=lambda p: p.name):
                    path = art.checked_path(path)
                    if (not path.is_file() or path.stem not in PHASES
                            or path.suffix.lower() not in (".png", ".jpg", ".jpeg")):
                        raise ValueError("Unexpected source entry: " + path.name)
                    if path.stem in candidates:
                        raise ValueError("Ambiguous phase: " + name + "/" + path.stem)
                    candidates[path.stem] = path
                phases, missing = {}, []
                for phase in PHASES:
                    if phase not in candidates:
                        phases[phase] = {"status": "missing_or_insufficient"}
                        missing.append(phase)
                        continue
                    path = candidates[phase]
                    data = art.bounded(path)
                    info = art.image_info(data)
                    if info["extension"] != (".jpg" if path.suffix.lower() == ".jpeg" else path.suffix.lower()):
                        raise ValueError("Original extension disagrees with encoded format: " + path.name)
                    if info["pixel_sha256"] in pixels:
                        raise ValueError("Duplicate decoded image: " + name + "/" + phase)
                    pixels.add(info["pixel_sha256"])
                    total += len(data)
                    if total > MAX_TOTAL:
                        raise ValueError("Selected originals exceed capacity")
                    member = ident + "/" + path.name
                    # Fixed ZIP metadata makes the backup content-addressed across runs.
                    entry = zipfile.ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0))
                    entry.create_system = 3
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, data, compress_type=zipfile.ZIP_STORED)
                    phases[phase] = {"status": "visual_candidate", "zip": BACKUP,
                                     "path": member, "sha256": info["sha256"],
                                     "size": info["dimensions"]}
                rows.append({"world": name, "phases": phases, "missing": missing})
        if backup.stat().st_size > MAX_TOTAL:
            raise ValueError("Backup exceeds supported archive capacity")
        backup_sha = art.sha_file(backup)
        backup_name = "selected-originals-" + backup_sha + ".zip"
        backup.rename(stage / backup_name)
        backup = stage / backup_name
        for row in rows:
            for item in row["phases"].values():
                if item["status"] == "visual_candidate":
                    item["zip"] = backup_name
        missing = sum(len(row["missing"]) for row in rows)
        counts = {"world_count": len(rows), "target": len(rows)*len(PHASES),
                  "candidate_count": len(rows)*len(PHASES)-missing,
                  "missing_count": missing,
                  "complete_visual_candidates": sum(not row["missing"] for row in rows)}
        audit = stage / "audit.json"
        audit.write_bytes(art.json_bytes({"schema": 1, **counts, "worlds": rows}))
        _, verified_counts, audit_sha = selection(audit, stage)
        if verified_counts != counts:
            raise ValueError("Captured audit readback mismatch")
        delivery = build(audit, stage, stage / "delivery", lot_bytes=lot_bytes)
        delivery_sha = art.sha_file(delivery / "manifest.json")
        readback = verify(delivery, expected_manifest_sha=delivery_sha)
        if (readback["complete_worlds"] != counts["complete_visual_candidates"]
                or readback["selected_phases"] != counts["candidate_count"]
                or art.sha_file(backup) != backup_sha or art.sha_file(audit) != audit_sha):
            raise ValueError("Intake delivery readback mismatch")
        receipt = {"schema": 1, "status": "preview_only_not_official",
                   "provenance": provenance, "backup_file": backup_name, "backup_sha256": backup_sha,
                   "audit_sha256": audit_sha, "delivery_manifest_sha256": delivery_sha,
                   "remote_backup_verified": False, **counts}
        raw = art.json_bytes(receipt)
        (stage / "receipt.json").write_bytes(raw)
        verify_intake(stage, expected_receipt_sha=art.sha(raw))
    return destination



def verify_intake(root, *, expected_receipt_sha=None):
    """Check the original ZIP (including incomplete worlds), audit and delivery."""
    root = art.checked_path(root)
    raw = art.bounded(root / "receipt.json", RECEIPT_LIMIT)
    digest = art.sha(raw)
    if expected_receipt_sha is not None and digest != expected_receipt_sha:
        raise ValueError("Intake receipt digest mismatch")
    receipt = json.loads(raw, object_pairs_hook=art.unique_object)
    if (not isinstance(receipt, dict) or type(receipt.get("schema")) is not int or receipt["schema"] != 1
            or receipt.get("status") != "preview_only_not_official"
            or receipt.get("remote_backup_verified") is not False):
        raise ValueError("Invalid intake receipt")
    art.text_field(receipt["provenance"], 2000)
    backup_sha = receipt["backup_sha256"]
    if not isinstance(backup_sha, str) or not art.SHA.fullmatch(backup_sha):
        raise ValueError("Invalid original backup digest")
    filename = "selected-originals-" + backup_sha + ".zip"
    if receipt["backup_file"] != filename:
        raise ValueError("Invalid original backup name")
    if {p.name for p in root.iterdir()} != {filename, "audit.json", "receipt.json", "delivery"}:
        raise ValueError("Unexpected intake inventory")
    backup = art.checked_path(root / filename)
    if not backup.is_file() or backup.stat().st_size > MAX_TOTAL or art.sha_file(backup) != backup_sha:
        raise ValueError("Original backup digest mismatch")
    rows, counts, audit_sha = selection(root / "audit.json", root)
    if audit_sha != receipt["audit_sha256"] or any(
            type(receipt.get(k)) is not int or receipt[k] != v for k,v in counts.items()):
        raise ValueError("Intake audit receipt mismatch")
    # Enforce exact backup inventory, including selected partial worlds.
    expected = {entry["source_name"]: entry["sha256"]
                for _,_,entries,_,_ in rows for entry in entries.values()}
    with zipfile.ZipFile(backup) as archive:
        members = archive.infolist()
        if len(members) != len(expected) or {m.filename for m in members} != set(expected):
            raise ValueError("Original backup inventory mismatch")
        for member in members:
            if art.sha(archive.read(member)) != expected[member.filename]:
                raise ValueError("Original backup member mismatch")
    delivery = root / "delivery"
    delivery_digest = receipt["delivery_manifest_sha256"]
    if not isinstance(delivery_digest, str) or not art.SHA.fullmatch(delivery_digest):
        raise ValueError("Invalid delivery manifest digest")
    result = verify(delivery, expected_manifest_sha=delivery_digest)
    from tools.living_worlds_batch_verify import MANIFEST_LIMIT
    manifest = json.loads(art.bounded(delivery / "manifest.json", MANIFEST_LIMIT),
                          object_pairs_hook=art.unique_object)
    if (manifest["audit_sha256"] != audit_sha
            or any(manifest[k] != v for k,v in counts.items())
            or len(manifest["worlds"]) != len(rows)):
        raise ValueError("Delivery is not bound to this audit")
    for actual, (ident,name,entries,_,missing) in zip(manifest["worlds"],rows):
        if (actual["id"],actual["name"],actual["images"],actual["missing"]) != (ident,name,entries,missing):
            raise ValueError("Delivery world selection mismatch")
    return {"receipt_sha256": digest, "receipt_pinned": expected_receipt_sha is not None,
            "backup_sha256": backup_sha, **counts, "lots": result["lots"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path, nargs="?")
    parser.add_argument("--provenance")
    parser.add_argument("--verify", action="store_true", help="Read back an existing intake without writing")
    parser.add_argument("--receipt-sha256", help="Independently retained receipt digest")
    parser.add_argument("--max-lot-mib", type=int, default=100)
    args = parser.parse_args(argv)
    try:
        if args.verify:
            if args.destination is not None or args.provenance is not None:
                parser.error("Verification takes only the intake directory and optional receipt digest")
            print("PREVIEW_INTAKE_VERIFIED", json.dumps(verify_intake(args.source, expected_receipt_sha=args.receipt_sha256)))
            return 0
        if args.destination is None or args.provenance is None or args.receipt_sha256 is not None:
            parser.error("Capture requires source, destination and --provenance")
        output = intake(args.source, args.destination, provenance=args.provenance,
                        lot_bytes=args.max_lot_mib*1024*1024)
        print("PREVIEW_INTAKE_COMPLETE", output)
        print("RECEIPT_SHA256", art.sha_file(output / "receipt.json"))
        return 0
    except (ValueError, OSError, TypeError, KeyError, AttributeError, zipfile.BadZipFile) as exc:
        print("INTAKE_BLOCKED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
