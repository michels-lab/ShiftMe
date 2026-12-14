"""Read-only previews and explicit collection-only imports.

Restoring a profile and adding a wallpaper pack are different intents.
The original recovery format/parser remains the single source of truth.
"""
from dataclasses import dataclass
from pathlib import Path
from io import BytesIO
from PIL import Image
import re
import tempfile

from .art import preview_ppm
from .archive_publish import notify
from .core import PHASES, Settings, bmp_info, load_settings
from .library import (ID, create_theme, digest, manifest_metadata, normalize,
                      originals, theme_dir, MAX_THEMES, MAX_TOTAL, MAX_MANIFEST, FORMATS)
from .full_backup import promote_library
from .locking import exclusive
from .recovery import _read_exact


@dataclass(frozen=True)
class CollectionPhase:
    phase: str
    dimensions: tuple
    thumbnail: bytes
    sha256: str
    render_dimensions: tuple = ()


@dataclass(frozen=True)
class CollectionPreview:
    name: str
    archive_sha256: str
    phases: tuple
    original_bytes: int


@dataclass(frozen=True)
class CollectionImportResult:
    ident: str
    name: str
    added: bool


def _collection_contents(path, expected_digest=None):
    settings, name, images, archive_sha = _read_exact(path, expected_digest)
    if settings.theme == "horizon" or set(images) != set(PHASES):
        raise ValueError("Agregar colección requiere un paquete .shiftme con seis imágenes originales. Usa Restaurar respaldo para los formatos históricos.")
    return name, images, archive_sha


def inspect_collection(path, *, progress=None):
    notify(progress, "Verificando paquete y originales", 0, 7)
    name, images, archive_sha = _collection_contents(path)
    phases = []
    for index, phase in enumerate(PHASES):
        notify(progress, "Vista previa: " + phase, index + 1, 7)
        data = images[phase]
        bmp = normalize(data)
        w, h, *_ = bmp_info(bmp)
        # Normalization already validated format, decode bounds and all bytes.
        # Report the encoded original, not the possibly downscaled render bitmap.
        with Image.open(BytesIO(data), formats=sorted(FORMATS)) as original:
            native = original.size
        phases.append(CollectionPhase(phase, native, preview_ppm(bmp, 196, 110), digest(data), (w, h)))
    notify(progress, "Seis fases verificadas", 7, 7)
    return CollectionPreview(name, archive_sha, tuple(phases), sum(map(len, images.values())))


def _existing_exact(root, name, images, progress):
    """Reuse only a fully readable collection with the same name and bytes.

    A similar name or manifest alone is not proof. Damaged entries remain
    untouched; they are never used as a successful import result.
    """
    parent = Path(root) / "themes"
    if parent.is_symlink() or (hasattr(parent, "is_junction") and parent.is_junction()):
        raise ValueError("Directorio de colecciones no seguro")
    if not parent.exists():
        return None
    items = sorted(p for p in parent.iterdir() if ID.fullmatch(p.name))
    wanted = {phase: digest(images[phase]) for phase in PHASES}
    for index, folder in enumerate(items):
        notify(progress, "Buscando colección idéntica", index, len(items))
        try:
            info = manifest_metadata(theme_dir(root, folder.name))
            if info["schema"] != 2 or info["name"] != name:
                continue
            if any(info["images"][p]["original_sha256"] != wanted[p] for p in PHASES):
                continue
            actual_name, actual_images = originals(root, folder.name)
            if actual_name == name and actual_images == images:
                return folder.name
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


class PartialCollectionImport(OSError):
    """A storage failure occurred after one or more complete directories moved."""
    def __init__(self, count):
        self.count = count
        super().__init__(f"Solo se agregaron {count} colecciones completas. Las anteriores se conservan; vuelve a intentar el lote.")


def _batch_paths(paths):
    paths = tuple(Path(p) for p in paths)
    if not 1 <= len(paths) <= MAX_THEMES:
        raise ValueError("Selecciona de 1 a 64 paquetes ShiftMe.")
    return paths


def inspect_collections(paths, *, progress=None):
    """Read every selected archive before offering a single confirmation."""
    paths = _batch_paths(paths)
    result, total = [], 0
    for i, path in enumerate(paths):
        notify(progress, "Revisando " + path.name, i, len(paths))
        preview = inspect_collection(path, progress=lambda label, done, steps:
            notify(progress, label, i*7+done, len(paths)*7))
        total += preview.original_bytes
        if total > MAX_TOTAL-MAX_MANIFEST:
            raise ValueError("El lote excede el límite de respaldo de originales.")
        result.append(preview)
    return tuple(result)


def add_collections(root, requests, expected, *, progress=None):
    """Stage and verify every new pack under the existing profile lock.

    No preference writes, activation, or replacement. Invalid input or capacity
    failure publishes nothing. A storage failure during the final directory
    moves may leave complete additions; retry reuses their exact originals.
    """
    if not isinstance(expected, Settings):
        raise ValueError("Preferencias esperadas inválidas")
    requests = tuple(requests)
    paths = _batch_paths(path for path, _ in requests)
    receipts = tuple(receipt for _, receipt in requests)
    if any(not isinstance(x, str) or not re.fullmatch(r"[0-9a-f]{64}", x) for x in receipts):
        raise ValueError("Confirma primero la vista previa de todos los paquetes")
    root = Path(root)
    with exclusive(root / "settings.lock"):
        if load_settings(root) != expected:
            raise ValueError("Las preferencias cambiaron; vuelve a abrir el lote.")
        with tempfile.TemporaryDirectory(prefix=".collection-batch-", dir=root) as tmp:
            stage = Path(tmp)
            results, mapping, total = [], {}, 0
            for i, (path, receipt) in enumerate(zip(paths, receipts)):
                notify(progress, "Verificando " + path.name, i, len(paths))
                name, images, _ = _collection_contents(path, receipt)
                total += sum(map(len, images.values()))
                if total > MAX_TOTAL-MAX_MANIFEST:
                    raise ValueError("El lote excede el límite de respaldo de originales.")
                ident = _existing_exact(root, name, images, progress)
                if ident is None:
                    ident = _existing_exact(stage, name, images, progress)
                if ident is not None:
                    results.append(CollectionImportResult(ident, name, False))
                    continue
                ident = create_theme(stage, name, images, progress=progress)
                mapping[i] = ident
                results.append(CollectionImportResult(ident, name, True))
            if load_settings(root) != expected:
                raise ValueError("Las preferencias cambiaron durante la preparación.")
            # Shared promotion validates the combined capacity before any move.
            if mapping:
                notify(progress, "Guardando colecciones verificadas", len(paths), len(paths))
                try:
                    promote_library(root, stage, mapping)
                except (OSError, ValueError) as exc:
                    moved = sum(not (stage/"themes"/ident).exists()
                                and (root/"themes"/ident).is_dir()
                                for ident in mapping.values())
                    if moved:
                        raise PartialCollectionImport(moved) from exc
                    raise
            return tuple(results)


def add_collection(root, path, expected, *, expected_digest, progress=None):
    """Single-pack compatibility uses the same staging and promotion path."""
    return add_collections(root, ((path, expected_digest),), expected,
                           progress=progress)[0]
