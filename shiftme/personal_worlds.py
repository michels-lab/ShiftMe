"""Optional personal Living Worlds library, separate from official artwork.

Read only until the existing explicit Add collection confirmation; no profile
access here. Every included pack is bound to its original-image receipt.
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


def inspect_included(root=None, *, progress=None):
    root = included_root() if root is None else Path(root)
    rows = receipt(root)
    selection = inspect_selection(tuple(root / row["file"] for row in rows), progress=progress)
    if len(selection.previews) != len(rows):
        raise ValueError("El inventario de mundos incluidos cambió.")
    for preview, row in zip(selection.previews, rows):
        if (preview.name != row["name"] or preview.archive_sha256 != row["sha256"]
                or {p.phase: p.sha256 for p in preview.phases} != row["phases"]):
            raise ValueError("Un mundo incluido no coincide con sus originales: " + row["name"])
    return selection
