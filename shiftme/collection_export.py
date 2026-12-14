"""Verified collection-only ZIP export, using the existing native pack contract."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import tempfile
import zipfile

from .archive_publish import new_destination, notify, publish_new
from .collection_transport import _materialize, TRANSPORT_LIMIT
from .core import PHASES, Settings, load_settings
from .library import ID, MAX_THEMES, MAX_TOTAL, MAX_MANIFEST, durable_originals, digest
from .locking import exclusive
from .recovery import _export_selected_locked, _read_exact


@dataclass(frozen=True)
class SharedLot:
    count: int
    bytes: int


def export_collection_lot(root, identifiers, expected, destination, *, progress=None):
    """Publish a single new ZIP after exact native readback; no profile changes."""
    ids = tuple(identifiers)
    if (not isinstance(expected, Settings) or not 1 <= len(ids) <= MAX_THEMES
            or any(not isinstance(i, str) or not ID.fullmatch(i) for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Selecciona colecciones personalizadas únicas de seis imágenes.")
    root = Path(root).resolve()
    dest = new_destination(root, destination)
    if dest.suffix.lower() != ".zip":
        raise ValueError("Usa la extensión .zip para compartir un lote.")
    with exclusive(root / "settings.lock"):
        if load_settings(root) != expected:
            raise ValueError("Las preferencias cambiaron; vuelve a abrir la exportación.")
        with tempfile.TemporaryDirectory(prefix=".shiftme-lot-", dir=dest.parent) as work:
            stage = Path(work)
            outer = stage / "lot.zip"
            receipts = []
            total = 0
            with zipfile.ZipFile(outer, "x", compression=zipfile.ZIP_STORED) as archive:
                for index, ident in enumerate(ids):
                    notify(progress, "Preparando colección", index, len(ids))
                    name, images = durable_originals(root, ident)
                    if set(images) != set(PHASES):
                        raise ValueError("Completa las seis imágenes antes de compartir: " + name)
                    total += sum(map(len, images.values()))
                    if total > MAX_TOTAL - MAX_MANIFEST:
                        raise ValueError("El lote excede el límite de originales.")
                    portable = Settings(theme=ident)
                    pack = stage / f"{index:02d}.shiftme"
                    _export_selected_locked(root, portable, pack, progress, collection_only=True)
                    actual, title, originals, sha = _read_exact(pack)
                    if actual != portable or title != name or originals != images:
                        raise ValueError("La colección cambió durante la exportación.")
                    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-_")[:64] or "coleccion"
                    member = f"{index+1:02d}-{slug}.shiftme"
                    archive.write(pack, member)
                    receipts.append((member, portable, name, sha, {p:digest(b) for p,b in images.items()}))
                    pack.unlink()
            with outer.open("rb+") as handle:
                handle.flush()
                os.fsync(handle.fileno())
            size = outer.stat().st_size
            if size > TRANSPORT_LIMIT:
                raise ValueError("El lote excede el límite de transporte.")
            # Use the *same* transport contract that the receiving app uses.
            with _materialize((outer,), progress) as (files, _, labels):
                if len(files) != len(receipts):
                    raise ValueError("Inventario de lote incompleto.")
                for path, label, (member, portable, name, sha, hashes) in zip(files, labels, receipts):
                    actual, title, images, _ = _read_exact(path, sha)
                    if (label != outer.name + " / " + member or actual != portable or title != name
                            or {p:digest(b) for p,b in images.items()} != hashes):
                        raise ValueError("No coincide la lectura final del lote.")
            if load_settings(root) != expected:
                raise ValueError("Las preferencias cambiaron durante la exportación.")
            notify(progress, "Publicando lote verificado", len(ids), len(ids))
            publish_new(outer, dest)
    return SharedLot(len(ids), size)
