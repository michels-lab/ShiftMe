"""Bound the central-directory allocation of all ShiftMe portable archives.

The format writers use ordinary single-disk ZIPs well below ZIP64 limits.
Validate the actual directory records, not merely the count claimed in EOCD,
before the standard ZIP reader allocates one ZipInfo per record.
"""
from contextlib import contextmanager
import struct
import zipfile

MAX_DIRECTORY = 2 * 1024 * 1024
EOCD = b"PK\x05\x06"
CENTRAL = b"PK\x01\x02"
LOCAL = b"PK\x03\x04"


def preflight_zip(handle, max_entries):
    handle.seek(0, 2)
    size = handle.tell()
    tail_size = min(size, 65535 + 22)
    handle.seek(size - tail_size)
    tail = handle.read(tail_size)
    pos = tail.rfind(EOCD)
    if pos < 0 or len(tail) - pos < 22:
        raise ValueError("ZIP sin directorio final válido.")
    _, disk, central_disk, disk_count, count, central_size, offset, comment = struct.unpack_from("<4s4H2LH", tail, pos)
    if (disk or central_disk or disk_count != count or not 1 <= count <= max_entries
            or not 46 * count <= central_size <= MAX_DIRECTORY
            or offset + central_size != size - tail_size + pos
            or pos + 22 + comment != len(tail)):
        raise ValueError("ZIP dividido, excesivo o con directorio no admitido.")
    handle.seek(0)
    if handle.read(4) != LOCAL:
        raise ValueError("El ZIP contiene un prefijo no admitido.")
    handle.seek(offset)
    directory = handle.read(central_size)
    if len(directory) != central_size:
        raise ValueError("Directorio ZIP incompleto.")
    cursor, actual = 0, 0
    first = offset
    while cursor < central_size:
        if central_size - cursor < 46 or directory[cursor:cursor + 4] != CENTRAL:
            raise ValueError("Registro de directorio ZIP inválido.")
        name, extra, note, volume = struct.unpack_from("<4H", directory, cursor + 28)
        local, = struct.unpack_from("<L", directory, cursor + 42)
        cursor += 46 + name + extra + note
        actual += 1
        if not name or volume or local >= offset or cursor > central_size or actual > count:
            raise ValueError("Cantidad o límites del directorio ZIP inválidos.")
        first = min(first, local)
    if actual != count or first != 0:
        raise ValueError("Cantidad del directorio ZIP no coincide o contiene prefijo.")
    handle.seek(0)


class _MetadataReader:
    """Cap ZipFile's initial metadata reads even if a file changes after preflight."""
    def __init__(self, handle):
        self.handle = handle
        self.metadata_only = True

    def __getattr__(self, name):
        return getattr(self.handle, name)

    def read(self, amount=-1):
        if self.metadata_only:
            if amount > MAX_DIRECTORY:
                raise ValueError("Directorio ZIP excede el límite.")
            if amount < 0:
                result = self.handle.read(MAX_DIRECTORY + 1)
                if len(result) > MAX_DIRECTORY:
                    raise ValueError("Directorio ZIP excede el límite.")
                return result
        return self.handle.read(amount)


@contextmanager
def open_bounded_zip(handle, max_entries):
    preflight_zip(handle, max_entries)
    reader = _MetadataReader(handle)
    with zipfile.ZipFile(reader) as archive:
        if not 1 <= len(archive.infolist()) <= max_entries:
            raise ValueError("Cantidad del directorio ZIP inválida.")
        reader.metadata_only = False
        yield archive
