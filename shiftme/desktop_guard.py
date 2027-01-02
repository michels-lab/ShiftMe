"""Non-retryable desktop interference, distinct from transient I/O errors."""
import os
from pathlib import Path


class DesktopConflict(OSError):
    """A retry could overwrite an external selection or uncertain result."""


class PreparationConflict(ValueError):
    """Desktop preconditions changed before the transaction began."""


CONFLICTS = (DesktopConflict, PreparationConflict)


def file_stamp(path):
    stat = Path(path).stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def local_wallpaper_path(value):
    """Classify OS paths without following UNC or device namespaces.

    The extended DOS-drive form is local; UNC, GLOBALROOT, named devices
    and drive-relative paths are not safe candidates for desktop file I/O.
    This does not probe whether a mapped drive is remote.
    """
    if not value:
        return False
    slash = chr(92)
    spelling = str(value).replace("/", slash)
    if spelling.startswith(slash*2):
        return (spelling.startswith(slash*2+"?"+slash)
                and len(spelling)>6 and spelling[4].isascii()
                and spelling[4].isalpha() and spelling[5:7]==":"+slash)
    if len(spelling)>=2 and spelling[1]==":":
        return len(spelling)>2 and spelling[2]==slash
    return Path(value).is_absolute()

def primary_snapshot(readback):
    """Track selection and local file replacement without opening remote files."""
    path = readback()
    if not path:
        return ("", None)
    spelling = os.path.normcase(str(path))
    if not local_wallpaper_path(path):
        return (spelling, None)
    try:
        stamp = file_stamp(path)
    except OSError:
        # Windows can report an inaccessible or no longer existing source.
        stamp = None
    return (spelling, stamp)
