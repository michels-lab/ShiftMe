"""Transaction-owned generated bitmaps; abandon only uncommitted new files."""
from hashlib import sha256
from pathlib import Path
import os
import re
import tempfile
from .core import read_bmp,bmp_info
from .archive_publish import publish_new
from .desktop_guard import local_wallpaper_path

MANAGED_NAME=re.compile(r"[0-9a-f]{64}\.bmp\Z")

def safe_generated_cache(root,name):
    parent=Path(root)/"generated"
    cache=parent/name
    if any(p.is_symlink() or (hasattr(p,"is_junction") and p.is_junction()) for p in (parent,cache)):
        raise ValueError("Unsafe generated cache link")
    return cache

def managed_files(cache):
    if not cache.exists():
        return []
    return [p for p in cache.iterdir() if MANAGED_NAME.fullmatch(p.name)
            and not p.is_symlink() and p.is_file()]

def verified_target(cache,data,preparation,*,limit):
    """Do not replace a preexisting hash-named file with unknown contents."""
    bmp_info(data)
    path=cache/(sha256(data).hexdigest()+".bmp")
    if path.is_symlink() or (hasattr(path,"is_junction") and path.is_junction()):
        raise ValueError("Unsafe generated image link")
    if path.exists():
        if not path.is_file():
            raise ValueError("Generated cache integrity mismatch; existing bytes preserved")
    else:
        if len(managed_files(cache))>=limit:
            raise OSError("Generated cache full; preserve prior wallpapers and review generated files")
        preparation.write(path,data)
    # Check the actual stored target, not merely its digest-shaped filename.
    if read_bmp(path)!=data:
        raise ValueError("Generated cache integrity mismatch; existing bytes preserved")
    return path

def prune_after_success(cache,current,keep,*,protected=(),validate=None):
    """Retain current/previous OS-backed images and prune only verified files.

    A readback failure or external selection change stops cleanup, not the
    already confirmed wallpaper operation. Unknown bytes are never removed.
    """
    try:
        paths=[Path(value) for value in protected if local_wallpaper_path(value)]
        def reserved(candidate):
            if candidate==current:
                return True
            for path in paths:
                try:
                    if os.path.samefile(candidate,path):
                        return True
                except OSError:
                    continue
            return False
        candidates=sorted((p for p in managed_files(cache) if not reserved(p)),
                          key=lambda p:p.stat().st_mtime_ns,reverse=True)
        # Reserved files may exceed the normal retention target; their
        # lifetime is controlled by Windows, not the cache quota.
        reserved_count=len(managed_files(cache))-len(candidates)
        for old in candidates[max(0,keep-reserved_count):]:
            try:
                if sha256(read_bmp(old)).hexdigest()+".bmp"==old.name:
                    if validate is not None and not validate():
                        break
                    old.unlink()
            except (OSError,ValueError):
                break
    except OSError:
        pass


class CachePreparation:
    """Preserve preexisting and possibly active files, including failed writes.

    Before the native setter boundary, a cancelled or failed preparation can
    remove only newly created, still-identical generated files. Once native
    mutation may have begun, retain all prepared targets for recovery.
    """
    def __init__(self):
        self.created=[]
        self.retained=False

    def __enter__(self):
        return self

    def write(self,path,data):
        path.parent.mkdir(parents=True,exist_ok=True)
        fd,name=tempfile.mkstemp(prefix=".shiftme-cache-",dir=path.parent)
        staged=Path(name)
        try:
            with os.fdopen(fd,"wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
                st=os.fstat(stream.fileno())
            if read_bmp(staged)!=data:
                raise OSError("Staged bitmap did not verify")
            # Exclusive publication: never replace a racing existing target.
            publish_new(staged,path)
            self.created.append((path,st.st_dev,st.st_ino,sha256(data).hexdigest()))
        finally:
            staged.unlink(missing_ok=True)

    def retain(self):
        self.retained=True

    def __exit__(self,*_):
        if self.retained:
            return
        for path,dev,ino,digest in reversed(self.created):
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                st=path.stat()
                if (st.st_dev,st.st_ino)!=(dev,ino) or sha256(read_bmp(path)).hexdigest()!=digest:
                    continue
                path.unlink()
            except (OSError,ValueError):
                pass
