"""Exclusive publication of a verified same-directory archive."""
import os
from pathlib import Path


def notify(progress,label,done,total):
    if progress is not None:
        progress(label,done,max(1,total))


def new_destination(root,destination):
    root=Path(root).resolve()
    raw=Path(destination)
    if raw.is_symlink() or raw.exists():
        raise FileExistsError("Choose a new destination")
    # Resolve the directory, not the leaf (including dangling symlinks).
    dest=raw.parent.resolve(strict=True)/raw.name
    if dest.is_relative_to(root):
        raise ValueError("Choose a new destination outside ShiftMe data")
    if dest.is_symlink() or dest.exists():
        raise FileExistsError("Choose a new destination")
    return dest

def publish_new(staged,destination):
    """Publish all bytes at once, never overwrite an existing destination.

    Windows os.rename fails if the destination exists and does not require
    NTFS hard links. This supports Windows removable filesystems that reject
    hard links. The caller must stage in the destination directory, verify and
    fsync first, and clean up any remaining staging file. On POSIX rename
    replaces existing paths, so retain the exclusive hard-link primitive.
    """
    if os.name=="nt":
        os.rename(staged,destination)
    else:
        os.link(staged,destination)
