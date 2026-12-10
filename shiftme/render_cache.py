"""Transaction-owned generated bitmaps; abandon only uncommitted new files."""
from hashlib import sha256
from .core import atomic_bytes,read_bmp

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
        existed=path.exists()
        atomic_bytes(path,data)
        if not existed:
            st=path.stat()
            self.created.append((path,st.st_dev,st.st_ino,sha256(data).hexdigest()))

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
