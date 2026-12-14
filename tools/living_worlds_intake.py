"""Capture explicitly selected phase folders into a verified portable preview delivery.

No guesses about phase assignment, no generation, approval or remote-backup claims.
Input folders and original bytes are read-only; the entire output is staged.
"""
import argparse
from pathlib import Path
import re
import zipfile

from shiftme.core import PHASES
from shiftme.library import MAX_THEMES, MAX_TOTAL, safe_name
from tools import living_worlds as art
from tools.living_worlds_batch import build, selection, DEFAULT_LOT_BYTES
from tools.living_worlds_batch_verify import verify

BACKUP = "selected-originals.zip"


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
                    archive.writestr(member, data)
                    phases[phase] = {"status": "visual_candidate", "zip": BACKUP,
                                     "path": member, "sha256": info["sha256"],
                                     "size": info["dimensions"]}
                rows.append({"world": name, "phases": phases, "missing": missing})
        if backup.stat().st_size > MAX_TOTAL:
            raise ValueError("Backup exceeds supported archive capacity")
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
        backup_sha = art.sha_file(backup)
        delivery = build(audit, stage, stage / "delivery", lot_bytes=lot_bytes)
        delivery_sha = art.sha_file(delivery / "manifest.json")
        readback = verify(delivery, expected_manifest_sha=delivery_sha)
        if (readback["complete_worlds"] != counts["complete_visual_candidates"]
                or readback["selected_phases"] != counts["candidate_count"]
                or art.sha_file(backup) != backup_sha or art.sha_file(audit) != audit_sha):
            raise ValueError("Intake delivery readback mismatch")
        receipt = {"schema": 1, "status": "preview_only_not_official",
                   "provenance": provenance, "backup_sha256": backup_sha,
                   "audit_sha256": audit_sha, "delivery_manifest_sha256": delivery_sha,
                   "remote_backup_verified": False, **counts}
        (stage / "receipt.json").write_bytes(art.json_bytes(receipt))
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--provenance", required=True)
    parser.add_argument("--max-lot-mib", type=int, default=100)
    args = parser.parse_args(argv)
    try:
        output = intake(args.source, args.destination, provenance=args.provenance,
                        lot_bytes=args.max_lot_mib*1024*1024)
        print("PREVIEW_INTAKE_COMPLETE", output)
        print("RECEIPT_SHA256", art.sha_file(output / "receipt.json"))
        return 0
    except (ValueError, OSError, TypeError, KeyError, zipfile.BadZipFile) as exc:
        print("INTAKE_BLOCKED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
