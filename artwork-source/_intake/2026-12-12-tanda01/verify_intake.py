"""Verify or restore this exact intake without mutating the backup."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent

def checked(path, size, sha):
    p = ROOT / path
    if p.is_symlink() or not p.is_file():
        raise ValueError(f"Missing or unsafe file: {path}")
    data = p.read_bytes()
    if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"Byte verification failed: {path}")
    return data

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", type=Path, help="New destination, never overwrite")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    restored = {}
    for record in manifest["files"]:
        storage = record["storage"]
        if storage["kind"] == "standalone_png":
            data = checked(storage["path"], record["bytes"], record["sha256"])
        elif storage["kind"] == "ordered_raw_parts":
            data = b"".join(checked(p["path"], p["bytes"], p["sha256"]) for p in storage["parts"])
        else:
            raise ValueError("Unknown storage format")
        if len(data) != record["bytes"] or hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"Whole-original verification failed: {record['path']}")
        path = Path(record["path"])
        if path.is_absolute() or ".." in path.parts or path in restored:
            raise ValueError("Invalid or duplicate restore path")
        restored[path] = data
        print("PASS", path, len(data), record["sha256"])
    if args.restore is not None:
        dest = args.restore.resolve()
        if dest.is_relative_to(ROOT):
            raise ValueError("Choose a destination outside the backup")
        dest.mkdir(parents=False, exist_ok=False)
        try:
            for path, data in restored.items():
                p = dest / path
                p.parent.mkdir(parents=True, exist_ok=True)
                with p.open("xb") as f:
                    f.write(data)
                if p.read_bytes() != data:
                    raise OSError("Restore readback failed")
        except BaseException:
            shutil.rmtree(dest)
            raise
    print(f"Verified {len(restored)} exact originals")

if __name__ == "__main__":
    main()
