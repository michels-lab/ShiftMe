"""Exclusive publication of a verified same-directory archive."""
import os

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
