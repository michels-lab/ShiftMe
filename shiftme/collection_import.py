"""Read-only previews and explicit collection-only imports.

Restoring a profile and adding a wallpaper pack are different intents.
The original recovery format/parser remains the single source of truth.
"""
from dataclasses import dataclass
from pathlib import Path

from .art import preview_ppm
from .archive_publish import notify
from .core import PHASES, Settings, bmp_info, load_settings
from .library import (ID, create_theme, digest, manifest_metadata, normalize,
                      originals, theme_dir)
from .locking import exclusive
from .recovery import _read_exact


@dataclass(frozen=True)
class CollectionPhase:
    phase: str
    dimensions: tuple
    thumbnail: bytes
    sha256: str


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
        phases.append(CollectionPhase(phase, (w, h), preview_ppm(bmp, 196, 110), digest(data)))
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


def add_collection(root, path, expected, *, expected_digest, progress=None):
    """Import under the profile lock without writing or rotating preferences.

    Revalidate the exact archive after consent. Never activate the new
    collection, apply wallpaper, pause/resume the scheduler or alter settings.
    """
    if not isinstance(expected, Settings):
        raise ValueError("Preferencias esperadas inválidas")
    if not isinstance(expected_digest, str) or len(expected_digest) != 64:
        raise ValueError("Confirma primero la vista previa del paquete")
    notify(progress, "Verificando paquete confirmado", 0, 1)
    name, images, _ = _collection_contents(path, expected_digest)
    root = Path(root)
    with exclusive(root / "settings.lock"):
        if load_settings(root) != expected:
            raise ValueError("Las preferencias cambiaron; vuelve a abrir la colección.")
        ident = _existing_exact(root, name, images, progress)
        if ident is not None:
            return CollectionImportResult(ident, name, False)
        ident = create_theme(root, name, images, progress=progress)
        # create_theme verifies all source/derived bytes before publication.
        # No callbacks after promotion; cancellation cannot be misreported.
        return CollectionImportResult(ident, name, True)
