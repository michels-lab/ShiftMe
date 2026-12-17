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


def primary_snapshot(readback):
    """Track selection and local file replacement without opening remote files."""
    path = readback()
    if not path:
        return ("", None)
    spelling = os.path.normcase(str(path))
    if spelling.replace("/", "\\").startswith("\\\\"):
        return (spelling, None)
    try:
        stamp = file_stamp(path)
    except OSError:
        # Windows can report an inaccessible or no longer existing source.
        stamp = None
    return (spelling, stamp)
