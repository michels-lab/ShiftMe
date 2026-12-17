"""Native collection selection from individual packs and distribution ZIPs.

A ZIP is only a transport envelope, never a profile backup. All members are
reviewed by the existing six-image importer before consent. On confirmation
the exact envelope and every reviewed pack are checked again. Extracted bytes
live in disposable private storage, never in the user library.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import stat
import struct
import tempfile
import zipfile

from .archive_publish import notify
from .collection_import import inspect_collections, add_collections
from .library import MAX_THEMES, MAX_TOTAL
from .recovery import LIMIT as PACK_LIMIT

# Account for each portable manifest and the bounded outer ZIP overhead.
TRANSPORT_LIMIT = MAX_TOTAL + MAX_THEMES * 65536 + 2 * 1024 * 1024
CHUNK = 1024 * 1024
MEMBER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,127}\.shiftme", re.IGNORECASE)


@dataclass(frozen=True)
class CollectionSelection:
    paths: tuple
    lot_digests: tuple
    previews: tuple
    labels: tuple


def _paths(paths):
    paths = tuple(Path(p).absolute() for p in paths)
    if not 1 <= len(paths) <= MAX_THEMES:
        raise ValueError("Selecciona de 1 a 64 archivos ShiftMe o ZIP.")
    if any(p.suffix.lower() not in (".shiftme", ".zip") for p in paths):
        raise ValueError("Selecciona únicamente archivos .shiftme o lotes ZIP.")
    return paths


def _sha(handle, progress, label):
    handle.seek(0)
    h = hashlib.sha256()
    count = 0
    while chunk := handle.read(CHUNK):
        count += len(chunk)
        if count > TRANSPORT_LIMIT:
            raise ValueError("El ZIP excede el límite de transporte.")
        h.update(chunk)
        notify(progress, label, count, TRANSPORT_LIMIT)
    return h.hexdigest()


def _regular(path, limit):
    if (path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
            or not path.is_file() or not 0 < path.stat().st_size <= limit):
        raise ValueError("Archivo de colección no seguro o demasiado grande.")


def _preflight(handle, remaining):
    """Bound the central directory before ZipFile allocates its entry objects.

    Generated ShiftMe lots are ordinary single-disk ZIPs, under 1.01 GiB.
    ZIP64, split archives, prepended executables and trailing junk are not
    part of this transport contract.
    """
    handle.seek(0, 2)
    size = handle.tell()
    tail_size = min(size, 65535 + 22)
    handle.seek(size-tail_size)
    tail = handle.read(tail_size)
    pos = tail.rfind(b"PK\x05\x06")
    if pos < 0 or len(tail)-pos < 22:
        raise ValueError("ZIP sin directorio final válido.")
    _, disk, central_disk, disk_count, count, central_size, offset, comment = struct.unpack_from("<4s4H2LH",tail,pos)
    if (disk or central_disk or disk_count != count or not 1 <= count <= remaining
            or central_size > 2*1024*1024 or central_size < 46*count
            or offset+central_size != size-tail_size+pos
            or pos+22+comment != len(tail)):
        raise ValueError("ZIP dividido, excesivo o con directorio no admitido.")
    handle.seek(0)
    if handle.read(4)!=b"PK\x03\x04":
        raise ValueError("El ZIP contiene un prefijo no admitido.")
    handle.seek(0)


def _members(archive, remaining):
    infos = archive.infolist()
    if not 1 <= len(infos) <= remaining:
        raise ValueError("El lote debe contener de 1 a 64 paquetes en total.")
    if min(info.header_offset for info in infos)!=0:
        raise ValueError("El ZIP contiene datos anteriores al primer paquete.")
    seen = set()
    for info in infos:
        name = info.filename
        mode = stat.S_IFMT(info.external_attr >> 16)
        if (not MEMBER.fullmatch(name) or name != info.orig_filename or info.is_dir()
                or mode not in (0, stat.S_IFREG) or info.flag_bits & 1
                or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or not 0 < info.file_size <= PACK_LIMIT or name.casefold() in seen):
            raise ValueError("El ZIP debe contener solo paquetes .shiftme únicos, sin carpetas ni enlaces.")
        seen.add(name.casefold())
    return infos


@contextmanager
def _materialize(paths, progress=None, expected_lots=None):
    """Snapshot ZIP members into numbered paths; never extract arbitrary names."""
    paths = _paths(paths)
    if expected_lots is not None and len(expected_lots) != len(paths):
        raise ValueError("La selección cambió después de la vista previa.")
    with tempfile.TemporaryDirectory(prefix="shiftme-transport-") as directory:
        work = Path(directory)
        files, digests, labels = [], [], []
        total = 0
        for index, path in enumerate(paths):
            notify(progress, "Verificando " + path.name, index, len(paths))
            if path.suffix.lower() == ".shiftme":
                _regular(path, PACK_LIMIT)
                total += path.stat().st_size
                files.append(path)
                labels.append(path.name)
                digests.append(None)
                if expected_lots is not None and expected_lots[index] is not None:
                    raise ValueError("La selección cambió después de la vista previa.")
            else:
                _regular(path, TRANSPORT_LIMIT)
                with path.open("rb") as handle:
                    digest = _sha(handle, progress, "Verificando ZIP: " + path.name)
                    if expected_lots is not None and digest != expected_lots[index]:
                        raise ValueError("El ZIP cambió después de la vista previa.")
                    digests.append(digest)
                    _preflight(handle, MAX_THEMES - len(files))
                    with zipfile.ZipFile(handle) as archive:
                        infos = _members(archive, MAX_THEMES - len(files))
                        declared = sum(info.file_size for info in infos)
                        if total + declared > TRANSPORT_LIMIT:
                            raise ValueError("La selección excede el límite de transporte.")
                        for info in infos:
                            target = work / f"{len(files):03d}.shiftme"
                            count = 0
                            with archive.open(info) as source, target.open("xb") as output:
                                while chunk := source.read(CHUNK):
                                    count += len(chunk)
                                    if count > info.file_size:
                                        raise ValueError("Tamaño del paquete ZIP inválido.")
                                    output.write(chunk)
                                    notify(progress, "Leyendo " + info.filename, count, info.file_size)
                            if count != info.file_size:
                                raise ValueError("Paquete ZIP incompleto.")
                            files.append(target)
                            labels.append(path.name + " / " + info.filename)
                        total += declared
                    if _sha(handle, progress, "Confirmando ZIP: " + path.name) != digest:
                        raise ValueError("El ZIP cambió durante la lectura.")
            if total > TRANSPORT_LIMIT or len(files) > MAX_THEMES:
                raise ValueError("La selección excede el límite de colecciones o transporte.")
        yield tuple(files), tuple(digests), tuple(labels)


def inspect_selection(paths, *, progress=None):
    paths = _paths(paths)
    with _materialize(paths, progress) as (files, digests, labels):
        previews = inspect_collections(files, progress=progress)
    return CollectionSelection(paths, digests, previews, labels)


def selected_indices(indices, count):
    """Canonical, nonempty set of explicitly reviewed package positions."""
    if type(count) is not int or not 1 <= count <= MAX_THEMES:
        raise ValueError("Selección de paquetes inválida.")
    if indices is None:
        return tuple(range(count))
    indices = tuple(indices)
    if (not indices or any(type(i) is not int or not 0 <= i < count for i in indices)
            or len(set(indices)) != len(indices)):
        raise ValueError("Selecciona al menos un paquete válido, sin duplicados.")
    return tuple(sorted(indices))


def add_selection(root, selection, expected, *, indices=None, progress=None):
    if not isinstance(selection, CollectionSelection) or not selection.previews:
        raise ValueError("Confirma primero la vista previa de los paquetes.")
    chosen = selected_indices(indices, len(selection.previews))
    with _materialize(selection.paths, progress, selection.lot_digests) as (files, _, labels):
        if labels != selection.labels or len(files) != len(selection.previews):
            raise ValueError("La selección cambió después de la vista previa.")
        requests = tuple((files[i], selection.previews[i].archive_sha256) for i in chosen)
        return add_collections(root, requests, expected, progress=progress)
