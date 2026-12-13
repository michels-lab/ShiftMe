"""Merge independently verified partial phase selections without overwriting art."""
import argparse
import json
from pathlib import Path
import re
import zipfile

from shiftme.core import PHASES
from tools import living_worlds as art
from tools.living_worlds_batch import selection


def read_audit(path):
    raw = art.bounded(path, 512 * 1024)
    return json.loads(raw, object_pairs_hook=art.unique_object), art.sha(raw)


def merge(audits, backups, destination):
    audits = tuple(art.checked_path(p) for p in audits)
    if not 2 <= len(audits) <= 64 or len(set(audits)) != len(audits):
        raise ValueError("Select 2–64 distinct audit files")
    worlds = {}
    sources = []
    for path in audits:
        obj, digest = read_audit(path)
        # Use the existing canonical validator, including native decoding,
        # ZIP member hashes, explicit slots and decoded pixel uniqueness.
        _, _, checked = selection(path, backups)
        if checked != digest:
            raise ValueError("Audit changed during validation")
        sources.append({"name": path.name, "sha256": digest})
        for row in obj["worlds"]:
            name = row["world"]
            ident = art.slug(re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"))
            target = worlds.setdefault(ident, {"world": name, "phases": {
                p: {"status": "missing_or_insufficient"} for p in PHASES}})
            if name != target["world"]:
                raise ValueError("Conflicting names for world: " + ident)
            for phase in PHASES:
                incoming = row["phases"][phase]
                if incoming["status"] != "visual_candidate":
                    continue
                previous = target["phases"][phase]
                if previous["status"] == "visual_candidate":
                    if (previous["sha256"], previous["size"]) != (incoming["sha256"], incoming["size"]):
                        raise ValueError("Conflicting selected phase: " + ident + "/" + phase)
                    continue  # identical verified bytes, keep first reference
                target["phases"][phase] = {k: incoming[k] for k in
                    ("status", "zip", "path", "sha256", "size")}
    rows = list(worlds.values())
    for row in rows:
        row["missing"] = [p for p in PHASES if row["phases"][p]["status"] == "missing_or_insufficient"]
    missing = sum(len(row["missing"]) for row in rows)
    output = {"schema": 1, "world_count": len(rows), "target": len(rows) * len(PHASES),
              "candidate_count": len(rows) * len(PHASES) - missing,
              "missing_count": missing, "complete_visual_candidates": sum(not row["missing"] for row in rows),
              "worlds": rows}
    with art.new_directory(destination) as stage:
        audit = stage / "audit.json"
        audit.write_bytes(art.json_bytes(output))
        # Revalidate the union, not just individual inputs. Catches cross-batch
        # duplicate pixels, combined capacity violations and changed backups.
        _, counts, digest = selection(audit, backups)
        (stage / "receipt.json").write_bytes(art.json_bytes({
            "schema": 1, "status": "preview_only_not_official",
            "sources": sources, "audit_sha256": digest, **counts}))
    return art.checked_path(destination)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backups", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("audits", nargs="+", type=Path)
    args = parser.parse_args(argv)
    try:
        path = merge(args.audits, args.backups, args.destination)
        print("MERGED_PREVIEW_AUDIT", path / "audit.json")
        print("AUDIT_SHA256", art.sha_file(path / "audit.json"))
        return 0
    except (ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        print("AUDIT_MERGE_BLOCKED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
