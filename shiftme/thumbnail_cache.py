"""Bounded regenerable preview bitmaps, never a wallpaper activation source.

A warm hit is bound to the immutable manifest and the source file identity.
Activation and backups still verify original full-resolution bytes independently.
"""
from hashlib import sha256
from io import BytesIO
import re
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

def _stamp(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe or missing image")
    st=path.stat()
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns

def _decode(path,side=SIDE):
    if path.is_symlink() or not path.is_file():
        return None
    with path.open("rb") as handle:
        raw=handle.read(MAX_BYTES+len(MAGIC)+33)
    if not raw.startswith(MAGIC) or len(raw)>MAX_BYTES+len(MAGIC)+32:
        return None
    digest=raw[len(MAGIC):len(MAGIC)+32]
    data=raw[len(MAGIC)+32:]
    if sha256(data).digest()!=digest:
        return None
    try:
        w,h,*_=bmp_info(data)
    except ValueError:
        return None
    return data if w<=side and h<=side else None

def _prune(cache,current):
    try:
        files=[p for p in cache.iterdir() if NAME.fullmatch(p.name)
               and p!=current and not p.is_symlink() and p.is_file()]
        for old in sorted(files,key=lambda p:p.stat().st_mtime_ns,reverse=True)[KEEP-1:]:
            # This namespace is disposable; never touch unknown names or links.
            if _decode(old) is not None:
                old.unlink(missing_ok=True)
    except (OSError,ValueError):
        pass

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
            safe_generated_cache(root,"thumbnails")
            if not path.is_symlink():
                atomic_bytes(path,MAGIC+sha256(data).digest()+data)
                _prune(path.parent,path)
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
