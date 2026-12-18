"""Installed personal Living Worlds catalog, distinct from official artwork.

Every included pack is bound to its original-image receipt. Reading the
catalog never changes user state; selection prepares only the chosen world.
"""
import json
from pathlib import Path
import re
import sys

from .collection_transport import inspect_selection
from .core import PHASES
from .library import MAX_THEMES, safe_name

STATUS = "personal_preview_not_official"
SHA = re.compile(r"[0-9a-f]{64}")
PACK = re.compile(r"[a-z0-9][a-z0-9-]{0,47}\.shiftme")
MANIFEST_LIMIT = 128 * 1024


def included_root():
    packaged = getattr(sys, "_MEIPASS", None)
    if packaged:
        return Path(packaged) / "personal-worlds"
    return Path(__file__).resolve().parents[1] / "build" / "personal-worlds"


def _object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Clave duplicada en el recibo de mundos personales.")
        obj[key] = value
    return obj


def receipt(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("La biblioteca personal incluida no está disponible.")
    manifest = root / "manifest.json"
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("Falta el recibo de los mundos incluidos.")
    with manifest.open("rb") as stream:
        raw = stream.read(MANIFEST_LIMIT + 1)
    if len(raw) > MANIFEST_LIMIT:
        raise ValueError("Recibo de mundos personales demasiado grande.")
    obj = json.loads(raw, object_pairs_hook=_object)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "status", "selection_sha256", "packs"}
            or type(obj["schema"]) is not int or obj["schema"] != 1 or obj["status"] != STATUS
            or not isinstance(obj["selection_sha256"], str) or not SHA.fullmatch(obj["selection_sha256"])
            or not isinstance(obj["packs"], list) or not 1 <= len(obj["packs"]) <= MAX_THEMES):
        raise ValueError("Recibo de mundos personales inválido.")
    rows = obj["packs"]
    names, files, originals = set(), set(), set()
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"file", "name", "sha256", "phases"}
                or not isinstance(row["file"], str) or not PACK.fullmatch(row["file"])
                or not isinstance(row["name"], str) or safe_name(row["name"]) != row["name"]
                or not isinstance(row["sha256"], str) or not SHA.fullmatch(row["sha256"])
                or not isinstance(row["phases"], dict) or set(row["phases"]) != set(PHASES)
                or any(not isinstance(x, str) or not SHA.fullmatch(x) for x in row["phases"].values())):
            raise ValueError("Entrada inválida de mundo personal.")
        if (row["file"] in files or row["name"].casefold() in names
                or len(set(row["phases"].values())) != len(PHASES)
                or originals.intersection(row["phases"].values())):
            raise ValueError("Mundo o fase duplicada en los paquetes incluidos.")
        files.add(row["file"])
        names.add(row["name"].casefold())
        originals.update(row["phases"].values())
        path = root / row["file"]
        if path.is_symlink() or not path.is_file():
            raise ValueError("Falta un paquete personal incluido.")
    if {p.name for p in root.iterdir()} != files | {"manifest.json"}:
        raise ValueError("La carpeta de mundos incluidos contiene archivos inesperados.")
    return rows


def _inspect_rows(root, rows, progress):
    selection = inspect_selection(tuple(root / row["file"] for row in rows), progress=progress)
    if len(selection.previews) != len(rows):
        raise ValueError("El inventario de mundos incluidos cambió.")
    for preview, row in zip(selection.previews, rows):
        if (preview.name != row["name"] or preview.archive_sha256 != row["sha256"]
                or {p.phase: p.sha256 for p in preview.phases} != row["phases"]):
            raise ValueError("Un mundo incluido no coincide con sus originales: " + row["name"])
    return selection

def inspect_included(root=None, *, progress=None):
    root = included_root() if root is None else Path(root)
    return _inspect_rows(root, receipt(root), progress)


def inspect_included_one(filename, root=None, *, progress=None):
    root = included_root() if root is None else Path(root)
    rows = [row for row in receipt(root) if row["file"] == filename]
    if len(rows) != 1:
        raise ValueError("La colección no pertenece al catálogo incluido.")
    return _inspect_rows(root, rows, progress)


def gallery_choices(root, themes, rows):
    """Match already stored worlds by name and all six original digests."""
    from .library import manifest_metadata, theme_dir
    indexed = {}
    for theme in themes:
        if theme.id == "horizon" or theme.phase_count != len(PHASES):
            continue
        try:
            meta = manifest_metadata(theme_dir(root, theme.id))
            key = (meta["name"], tuple(meta["images"][p]["original_sha256"] for p in PHASES))
            indexed.setdefault(key, theme.id)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    choices = {}
    if any(t.id == "horizon" for t in themes):
        choices["Horizon [horizon]"] = "horizon"
    for row in rows:
        key = (row["name"], tuple(row["phases"][p] for p in PHASES))
        choices[row["name"] + " · Incluida"] = indexed.get(key, "included:" + row["file"])
    known = set(choices.values())
    for t in themes:
        if t.id not in known:
            choices[f"{t.name} [{t.id[:8]}]" + (" · 4/6: completar" if t.phase_count < len(PHASES) else "")] = t.id
    return choices
