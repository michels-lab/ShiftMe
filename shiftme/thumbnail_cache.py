"""Bounded regenerable preview bitmaps, never a wallpaper activation source.

A warm hit is bound to the immutable manifest and the source file identity.
Activation and backups still verify original full-resolution bytes independently.
"""
from hashlib import sha256
from io import BytesIO
import re
import os
from threading import Lock
from PIL import Image
from .art import verified_file_preview_ppm
from .core import PHASES, atomic_bytes, bmp_info
from .library import theme_dir, manifest_metadata, verified_image
from .render_cache import safe_generated_cache

SIDE=1350
HEIGHT=1350
SMALL_SIDE=640
KEEP=48
MAX_BYTES=SIDE*HEIGHT*3+4096
MAGIC=b"SMTH1"
NAME=re.compile(r"[0-9a-f]{64}\.thumb\Z")
_CACHE_WRITE=Lock()

def _stamp(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe or missing image")
    st=path.stat()
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns

def _decode(path,side=SIDE):
    if path.is_symlink() or not path.is_file():
        return None
    prefix_size=len(MAGIC)+32
    limit=min(MAX_BYTES,((side*3+3)&~3)*side+4096)
    with path.open("rb") as handle:
        # Reading with MAX_BYTES reserved the largest tier even for a tiny
        # thumbnail. Read only the observed bounded payload, without a copy.
        size=os.fstat(handle.fileno()).st_size
        if not prefix_size+54<=size<=prefix_size+limit:
            return None
        prefix=handle.read(prefix_size)
        if len(prefix)!=prefix_size or not prefix.startswith(MAGIC):
            return None
        data=handle.read(size-prefix_size+1)
    if len(data)!=size-prefix_size or sha256(data).digest()!=prefix[len(MAGIC):]:
        return None
    try:
        w,h,*_=bmp_info(data)
    except ValueError:
        return None
    return data if w<=side and h<=side else None

def _reserve(cache,current):
    """Make one bounded slot without deleting unrecognized or linked data.

    If the namespace is full of damaged/unknown entries, decline persistence
    and use the fresh in-memory preview rather than growing without limit.
    Called under the single-process cache writer lock.
    """
    if not cache.exists():
        return True
    try:
        files=[p for p in cache.iterdir() if NAME.fullmatch(p.name) and p!=current]
        needed=max(0,len(files)-(KEEP-1))
        if not needed:
            return True
        candidates=[p for p in files if not p.is_symlink() and p.is_file()]
        for old in sorted(candidates,key=lambda p:p.stat().st_mtime_ns):
            if _decode(old) is None:
                continue
            old.unlink(missing_ok=True)
            needed-=1
            if not needed:
                return True
        return False
    except (OSError,ValueError):
        return False

def preview_source(root,theme,phase,check=lambda:None,*,side=SIDE):
    if side not in (SMALL_SIDE,SIDE):
        raise ValueError("Invalid preview cache tier")
    folder=theme_dir(root,theme)
    manifest=manifest_metadata(folder)
    source=folder/(phase+".bmp")
    # Legacy collections do not have a digest contract; retain their prior behavior.
    if manifest["schema"]!=2:
        return verified_image(folder,manifest,phase,".bmp")
    if phase not in manifest["images"]:
        raise ValueError("Invalid phase")
    stamp=_stamp(source)
    key=sha256(repr((2,theme,phase,side,manifest["images"][phase]["bmp_sha256"],stamp)).encode()).hexdigest()
    path=None
    try:
        cache=safe_generated_cache(root,"thumbnails")
        path=cache/(key+".thumb")
        data=_decode(path,side)
        if data is not None and _stamp(source)==stamp and manifest_metadata(folder)==manifest:
            check()
            return data
    except (OSError,ValueError):
        path=None
    check()
    ppm=verified_file_preview_ppm(source,manifest["images"][phase]["bmp_sha256"],side,side,check)
    with Image.open(BytesIO(ppm),formats=["PPM"]) as image:
        out=BytesIO()
        image.save(out,format="BMP")
        data=out.getvalue()
    if _stamp(source)!=stamp or manifest_metadata(folder)!=manifest:
        raise ValueError("Collection changed during preview preparation")
    check()
    if path is not None:
        try:
            with _CACHE_WRITE:
                safe_generated_cache(root,"thumbnails")
                if not path.is_symlink() and _reserve(path.parent,path):
                    atomic_bytes(path,MAGIC+sha256(data).digest()+data)
        except (OSError,ValueError):
            pass
    return data


def warm_phase(root,theme,phase,check,*,side):
    """Prepare only a modern custom phase; never activate or mutate a profile."""
    check()
    if theme=="horizon" or phase not in PHASES:
        return False
    folder=theme_dir(root,theme)
    if manifest_metadata(folder)["schema"]!=2:
        return False
    preview_source(root,theme,phase,check,side=side)
    check()
    return True
