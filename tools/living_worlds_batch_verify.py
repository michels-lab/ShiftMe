"""Offline batch gallery and independent byte-level delivery verification.

This validates new preview deliveries, not artistic approval or GitHub backup.
No network, live profile access, extraction, or mutations.
"""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import re
import zipfile

from shiftme.core import PHASES, PHASE_LABELS, Schedule
from shiftme.library import MAX_THEMES, MAX_TOTAL, safe_name
from shiftme.recovery import verify_bundle
from tools import living_worlds as art
from tools.living_worlds_delivery import review_html

MANIFEST_LIMIT = 2 * 1024 * 1024
HTML_LIMIT = 2 * 1024 * 1024


def gallery_html(report):
    """Generate a single offline entrance; never present incomplete worlds as packs."""
    cards = []
    for row in report["worlds"]:
        ident = art.slug(row["id"])
        name = escape(safe_name(row["name"]))
        missing = row["missing"]
        if missing:
            labels = ", ".join(escape(PHASE_LABELS[p]) for p in missing)
            cards.append(f'<article><h2>{name}</h2><p>{6-len(missing)}/6 · Incompleto</p><p>Faltan: {labels}</p></article>')
            continue
        image = row["images"]["noon"]["file"]
        if image not in ("noon.png", "noon.jpg"):
            raise ValueError("Invalid gallery image path")
        cards.append(f'<article><img loading="lazy" src="{ident}/originals/{image}" alt="{name} · Mediodía">'
                     f'<h2>{name}</h2><p>6/6 · Vista previa completa</p>'
                     f'<a href="{ident}/review.html">Explorar las seis fases</a> '
                     f'<a href="{ident}/{ident}.shiftme" download>Paquete ShiftMe</a></article>')
    lots = []
    for index, row in enumerate(report["distribution_lots"], 1):
        filename = f"lots/living-worlds-preview-{index:02d}.zip"
        if row["file"] != filename:
            raise ValueError("Invalid lot path")
        lots.append(f'<li><a href="{filename}" download>Lote {index:02d}</a> · '
                    f'{len(row["worlds"])} colecciones · {row["bytes"]/1024**2:.2f} MiB</li>')
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ShiftMe · Living Worlds</title><style>
:root{{color-scheme:dark;font-family:Segoe UI,system-ui,sans-serif;background:#10131c;color:#edf1fb}}
body{{max-width:1500px;margin:auto;padding:clamp(16px,4vw,48px)}}
h1{{font-size:clamp(2rem,5vw,4rem);margin:.2em 0}} h2{{font-size:1.15rem}}
p,li{{color:#bfc9df;line-height:1.5}} a{{color:#c0d1ff;display:inline-block;margin:4px 12px 4px 0}}
a:focus-visible{{outline:3px solid #c0d1ff}} .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:20px}}
article{{border:1px solid #39415a;border-radius:12px;padding:14px;background:#191f2c;overflow-wrap:anywhere}}
img{{width:100%;aspect-ratio:16/9;object-fit:contain;background:#090b12;border-radius:8px}}
</style></head><body><small>SHIFTME · LIVING WORLDS</small><h1>Explora tus mundos</h1>
<p>{report["complete_visual_candidates"]} colecciones completas · {report["candidate_count"]}/{report["target"]} fases seleccionadas.</p>
<p>Vista previa no oficial. Abre un mundo para comparar sus seis imágenes originales. Los mundos incompletos no tienen descarga.</p>
<main class="grid">{''.join(cards)}</main><h2>Paquetes por lote</h2>
<p>Extrae los ZIP y usa Agregar colección en ShiftMe; no uses Restaurar biblioteca. No se cambia automáticamente el fondo.</p>
<ul>{''.join(lots) or '<li>No hay colecciones completas.</li>'}</ul>
<p><a href="manifest.json">Manifiesto de integridad</a></p></body></html>
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hash_file(path, digest, limit=MAX_TOTAL):
    path = art.checked_path(path)
    require(isinstance(digest, str) and art.SHA.fullmatch(digest), "Invalid digest")
    require(path.is_file() and 0 < path.stat().st_size <= limit, "Missing or oversized delivery file")
    require(art.sha_file(path) == digest, "Delivery digest mismatch: " + path.name)
    return path.stat().st_size


def verify(root, *, expected_manifest_sha=None):
    """Read back exact originals, native packages, viewers and lot coverage.

    An optional separately retained manifest digest detects manifest replacement.
    Without that receipt, this establishes internal consistency only.
    """
    root = art.checked_path(root)
    raw = art.bounded(root / "manifest.json", MANIFEST_LIMIT)
    manifest_sha = art.sha(raw)
    if expected_manifest_sha is not None:
        require(art.SHA.fullmatch(expected_manifest_sha) and manifest_sha == expected_manifest_sha,
                "Manifest digest mismatch")
    report = json.loads(raw, object_pairs_hook=art.unique_object)
    require(isinstance(report, dict) and type(report.get("schema")) is int and report["schema"] == 1
            and report.get("status") == "preview_only_not_official", "Invalid preview manifest")
    require(isinstance(report["audit_sha256"], str) and art.SHA.fullmatch(report["audit_sha256"]), "Invalid audit digest")
    rows = report["worlds"]
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_THEMES, "Invalid world count")
    files = {"manifest.json", "index.html"}
    directories = set()
    packs, seen, pixels = {}, set(), set()
    count, total = 0, 0
    for row in rows:
        ident, name = art.slug(row["id"]), safe_name(row["name"])
        require(ident not in seen, "Duplicate world identity")
        seen.add(ident)
        entries, missing = row["images"], row["missing"]
        require(isinstance(entries, dict) and set(entries) <= set(PHASES)
                and missing == [p for p in PHASES if p not in entries], "Invalid phase coverage")
        count += len(entries)
        images = {}
        for phase, entry in entries.items():
            filename = entry["file"]
            require(filename in (phase+".png", phase+".jpg"), "Unsafe phase file")
            require(type(entry["bytes"]) is int and 0 < entry["bytes"] <= art.MAX_IMAGE
                    and isinstance(entry["sha256"], str) and art.SHA.fullmatch(entry["sha256"])
                    and isinstance(entry["pixel_sha256"], str) and art.SHA.fullmatch(entry["pixel_sha256"])
                    and isinstance(entry["dimensions"], list) and len(entry["dimensions"]) == 2
                    and all(type(n) is int and n > 0 for n in entry["dimensions"]), "Invalid image metadata")
            require(entry["pixel_sha256"] not in pixels, "Duplicate decoded image")
            pixels.add(entry["pixel_sha256"])
            total += entry["bytes"]
            require(total <= MAX_TOTAL, "Delivery exceeds original byte limit")
            if not missing:
                rel = f"{ident}/originals/{filename}"
                files.add(rel)
                data = art.bounded(root / rel)
                meta = art.image_info(data)
                require(filename == phase + meta.pop("extension")
                        and all(entry[k] == v for k,v in meta.items()), "Original mismatch: " + rel)
                images[phase] = data
        if missing:
            require("package" not in row, "Incomplete world has a package")
            continue
        directories.update((ident, ident+"/originals"))
        package = row["package"]
        rel = f"{ident}/{ident}.shiftme"
        require(package["file"] == rel and package["automation"] is False, "Invalid package metadata")
        files.add(rel)
        size = hash_file(root / rel, package["sha256"])
        settings, actual_name, actual_images = verify_bundle(root / rel)
        require(actual_name == name and actual_images == images and not settings.automatic
                and settings.schedule == Schedule() and settings.display_mode == "system",
                "Native package content mismatch: " + ident)
        packs[ident] = (size, package["sha256"])
        rel = f"{ident}/review.html"
        files.add(rel)
        expected = review_html({"world":ident,"revision":"review","images":entries}).encode("utf-8")
        # Path.write_text may emit CRLF on Windows.
        require(art.bounded(root / rel, HTML_LIMIT).replace(b"\r\n",b"\n") == expected,
                "Viewer mismatch: " + ident)
    expected_counts = {"world_count":len(rows), "target":len(rows)*len(PHASES),
                       "candidate_count":count,"missing_count":len(rows)*len(PHASES)-count,
                       "complete_visual_candidates":len(packs)}
    require(all(type(report.get(k)) is int and report[k] == v for k,v in expected_counts.items()),
            "Manifest counts mismatch")
    lots = report["distribution_lots"]
    require(isinstance(lots,list) and len(lots) <= len(packs), "Invalid distribution lots")
    if lots:
        directories.add("lots")
    covered = set()
    for index, lot in enumerate(lots,1):
        rel = f"lots/living-worlds-preview-{index:02d}.zip"
        require(lot["file"] == rel, "Unexpected lot name")
        files.add(rel)
        size = hash_file(root / rel, lot["sha256"], MAX_TOTAL + 2*1024*1024)
        require(type(lot["bytes"]) is int and lot["bytes"] == size, "Lot size mismatch")
        worlds = lot["worlds"]
        require(isinstance(worlds,list) and bool(worlds) and len(set(worlds)) == len(worlds)
                and set(worlds) <= packs.keys() and not (covered & set(worlds)), "Invalid lot coverage")
        covered.update(worlds)
        with zipfile.ZipFile(root / rel) as archive:
            expected = {w+".shiftme":packs[w] for w in worlds}
            infos = archive.infolist()
            require(len(infos) == len(expected) and {i.filename for i in infos} == set(expected),
                    "Lot inventory mismatch")
            for info in infos:
                length, digest = expected[info.filename]
                require(info.file_size == length and info.compress_type == zipfile.ZIP_STORED
                        and not info.flag_bits & 1, "Invalid lot member")
                h = hashlib.sha256()
                with archive.open(info) as handle:
                    while chunk := handle.read(1024*1024):
                        h.update(chunk)
                require(h.hexdigest() == digest, "Lot member mismatch")
    require(covered == packs.keys(), "Missing package in distribution lots")
    require(art.bounded(root / "index.html", HTML_LIMIT).replace(b"\r\n",b"\n")
            == gallery_html(report).encode("utf-8"), "Gallery index mismatch")
    # Inspect only expected directories, and reject unrelated files or links.
    for rel in ["", *sorted(directories)]:
        folder = art.checked_path(root / rel)
        prefix = rel + "/" if rel else ""
        expected = {p[len(prefix):] for p in files | directories
                    if p.startswith(prefix) and "/" not in p[len(prefix):] and p != rel}
        actual = {p.name for p in folder.iterdir()}
        require(actual == expected, "Unexpected delivery inventory: " + (rel or "."))
    return {"manifest_sha256":manifest_sha, "complete_worlds":len(packs), "lots":len(lots),
            "selected_phases":count, "manifest_pinned":expected_manifest_sha is not None}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--manifest-sha256", help="Digest retained independently at delivery")
    args = parser.parse_args(argv)
    try:
        print("PREVIEW_INTEGRITY_PASS", json.dumps(verify(args.directory, expected_manifest_sha=args.manifest_sha256)))
        return 0
    except (ValueError, OSError, TypeError, KeyError, zipfile.BadZipFile) as exc:
        print("PREVIEW_INTEGRITY_BLOCKED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
