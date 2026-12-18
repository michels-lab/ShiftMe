"""Native collection selection from individual packs and distribution ZIPs.

A ZIP is only a transport envelope, never a profile backup. All members are
reviewed by the existing six-image importer before consent. On confirmation
the exact envelope and every reviewed pack are checked again. Extracted bytes
live in disposable private storage, never in the user library.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
import tempfile
import zipfile

from .archive_publish import notify
from .collection_import import inspect_collections, add_collections
from .library import MAX_THEMES, MAX_TOTAL, safe_name
from .recovery import LIMIT as PACK_LIMIT

# Account for each portable manifest and the bounded outer ZIP overhead.
TRANSPORT_LIMIT = MAX_TOTAL + MAX_THEMES * 65536 + 2 * 1024 * 1024
PREVIEW_MANIFEST_LIMIT = 2 * 1024 * 1024
PREVIEW_README_LIMIT = 64 * 1024
CHUNK = 1024 * 1024
MEMBER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,127}\.shiftme", re.IGNORECASE)
SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class CollectionSelection:
    paths: tuple
    lot_digests: tuple
    previews: tuple
    labels: tuple
    expected_names: tuple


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


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("El manifiesto de vista previa tiene campos duplicados.")
        result[key] = value
    return result


def _preview_members(archive, remaining):
    infos = archive.infolist()
    if min(info.header_offset for info in infos) != 0:
        raise ValueError("El ZIP contiene datos anteriores al primer paquete.")
    by_name = {}
    seen_names = set()
    for info in infos:
        name = info.filename
        mode = stat.S_IFMT(info.external_attr >> 16)
        if (name != info.orig_filename or info.is_dir()
                or mode not in (0, stat.S_IFREG) or info.flag_bits & 1
                or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or name.casefold() in seen_names):
            raise ValueError("Lote de vista previa con entradas no admitidas.")
        seen_names.add(name.casefold())
        by_name[name] = info
    manifest_info = by_name.get("manifest.json")
    readme_info = by_name.get("LEEME.txt")
    if (manifest_info is None or readme_info is None
            or not 0 < manifest_info.file_size <= PREVIEW_MANIFEST_LIMIT
            or not 0 < readme_info.file_size <= PREVIEW_README_LIMIT):
        raise ValueError("Manifiesto o LEEME.txt de vista previa inválido.")
    manifest = json.loads(archive.read(manifest_info), object_pairs_hook=_unique_object)
    if (not isinstance(manifest, dict) or set(manifest) != {"status", "revision", "packs"}
            or manifest["status"] != "preview_only_not_official"
            or type(manifest["revision"]) is not int or manifest["revision"] != 12
            or not isinstance(manifest["packs"], list)
            or not 1 <= len(manifest["packs"]) <= remaining):
        raise ValueError("El lote no es una vista previa ShiftMe v12 válida.")
    archive.read(readme_info)
    rows = []
    seen_files, seen_worlds = set(), set()
    for row in manifest["packs"]:
        if not isinstance(row, dict) or set(row) != {"world", "file", "bytes", "sha256"}:
            raise ValueError("Entrada de paquete de vista previa inválida.")
        world = safe_name(row["world"])
        name = row["file"]
        if (not isinstance(name, str) or not MEMBER.fullmatch(name)
                or name.casefold() in seen_files
                or world.casefold() in seen_worlds
                or type(row["bytes"]) is not int or not 0 < row["bytes"] <= PACK_LIMIT
                or not isinstance(row["sha256"], str) or not SHA256.fullmatch(row["sha256"])):
            raise ValueError("Metadatos de paquete de vista previa inválidos.")
        info = by_name.get(name)
        if info is None or info.file_size != row["bytes"]:
            raise ValueError("El paquete no coincide con el manifiesto de vista previa.")
        seen_files.add(name.casefold())
        seen_worlds.add(world.casefold())
        expected_name = safe_name(world + " — vista previa")
        rows.append((info, world, expected_name, row["sha256"]))
    expected = {"manifest.json", "LEEME.txt"}
    expected.update(info.filename for info, _, _, _ in rows)
    if set(by_name) != expected:
        raise ValueError("El lote de vista previa contiene archivos no declarados.")
    return rows


@contextmanager
def _materialize(paths, progress=None, expected_lots=None):
    """Snapshot ZIP members into numbered paths; never extract arbitrary names."""
    paths = _paths(paths)
    if expected_lots is not None and len(expected_lots) != len(paths):
        raise ValueError("La selección cambió después de la vista previa.")
    with tempfile.TemporaryDirectory(prefix="shiftme-transport-") as directory:
        work = Path(directory)
        files, digests, labels, expected_names = [], [], [], []
        total = 0
        for index, path in enumerate(paths):
            notify(progress, "Verificando " + path.name, index, len(paths))
            if path.suffix.lower() == ".shiftme":
                _regular(path, PACK_LIMIT)
                total += path.stat().st_size
                files.append(path)
                labels.append(path.name)
                expected_names.append(None)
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
                    remaining = MAX_THEMES - len(files)
                    _preflight(handle, remaining + 2)
                    with zipfile.ZipFile(handle) as archive:
                        names = {info.filename for info in archive.infolist()}
                        if "manifest.json" in names or "LEEME.txt" in names:
                            packages = _preview_members(archive, remaining)
                            preview_only = True
                        else:
                            packages = [(info, None, None, None)
                                        for info in _members(archive, remaining)]
                            preview_only = False
                        declared = sum(info.file_size for info, _, _, _ in packages)
                        if total + declared > TRANSPORT_LIMIT:
                            raise ValueError("La selección excede el límite de transporte.")
                        for info, world, expected_name, expected_digest in packages:
                            target = work / f"{len(files):03d}.shiftme"
                            count = 0
                            member_hash = hashlib.sha256()
                            with archive.open(info) as source, target.open("xb") as output:
                                while chunk := source.read(CHUNK):
                                    count += len(chunk)
                                    if count > info.file_size:
                                        raise ValueError("Tamaño del paquete ZIP inválido.")
                                    output.write(chunk)
                                    member_hash.update(chunk)
                                    notify(progress, "Leyendo " + info.filename, count, info.file_size)
                            if count != info.file_size:
                                raise ValueError("Paquete ZIP incompleto.")
                            if expected_digest is not None and member_hash.hexdigest() != expected_digest:
                                raise ValueError("SHA-256 del paquete de vista previa inválido.")
                            files.append(target)
                            labels.append(
                                f"Vista previa no oficial · {path.name} / {world}"
                                if preview_only else path.name + " / " + info.filename)
                            expected_names.append(expected_name)
                        total += declared
                    if _sha(handle, progress, "Confirmando ZIP: " + path.name) != digest:
                        raise ValueError("El ZIP cambió durante la lectura.")
            if total > TRANSPORT_LIMIT or len(files) > MAX_THEMES:
                raise ValueError("La selección excede el límite de colecciones o transporte.")
        yield tuple(files), tuple(digests), tuple(labels), tuple(expected_names)


def inspect_selection(paths, *, progress=None):
    paths = _paths(paths)
    with _materialize(paths, progress) as (files, digests, labels, expected_names):
        previews = inspect_collections(files, progress=progress)
    if any(expected is not None and expected != preview.name
           for expected, preview in zip(expected_names, previews)):
        raise ValueError("El nombre del paquete no coincide con el manifiesto de vista previa.")
    return CollectionSelection(paths, digests, previews, labels, expected_names)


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
    with _materialize(selection.paths, progress, selection.lot_digests) as (
            files, _, labels, expected_names):
        if (labels != selection.labels or expected_names != selection.expected_names
                or len(files) != len(selection.previews)):
            raise ValueError("La selección cambió después de la vista previa.")
        requests = tuple((files[i], selection.previews[i].archive_sha256) for i in chosen)
        return add_collections(root, requests, expected, progress=progress)
