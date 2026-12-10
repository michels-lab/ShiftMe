"""Bounded primary-screen image adaptation; no original or registry mutation."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from PIL import Image, ImageOps
from .core import MAX_IMAGE, bmp_info, read_bmp
from .render_cache import CachePreparation

MAX_SIDE = 4096
CACHE_NAME = re.compile(r"[0-9a-f]{64}\.bmp")
CACHE_KEEP = 8

def bounded_size(size, limit=MAX_SIDE):
    w,h=size
    if type(w) is not int or type(h) is not int or w<1 or h<1 or not 1<=limit<=MAX_SIDE:
        raise ValueError("Invalid display dimensions")
    scale=min(1,limit/max(w,h))
    return max(1,round(w*scale)),max(1,round(h*scale))

def render(data, size, mode):
    if mode not in ("fit","fill"):
        raise ValueError("Expected fit or fill")
    bmp_info(data)
    target=bounded_size(size)
    with Image.open(BytesIO(data),formats=["BMP"]) as source:
        rgb=source.convert("RGB")
        if mode=="fit":
            result=ImageOps.pad(rgb,target,method=Image.Resampling.LANCZOS,color=(0,0,0))
        else:
            result=ImageOps.fit(rgb,target,method=Image.Resampling.LANCZOS)
        out=BytesIO()
        result.save(out,format="BMP")
    value=out.getvalue()
    if len(value)>MAX_IMAGE or bmp_info(value)[:2]!=target:
        raise ValueError("Invalid rendered wallpaper")
    return value

def preview(data, size, mode):
    if mode=="system":
        return data
    w,h=bounded_size(size,560)
    if h>315:
        w,h=max(1,round(w*315/h)),315
    return render(data,(w,h),mode)

def managed_files(cache):
    if not cache.exists():
        return []
    return [p for p in cache.iterdir() if CACHE_NAME.fullmatch(p.name)
            and not p.is_symlink() and p.is_file()]

class DisplayAdapter:
    def __init__(self, root, adapter, size):
        self.root=Path(root)
        self.adapter=adapter
        self.size=size
    def apply(self,path,mode,*,size=None,before_apply=None):
        if mode=="system":
            if before_apply is not None:
                before_apply()
            self.adapter(path)
            return
        data=render(read_bmp(path),self.size() if size is None else size,mode)
        parent=self.root/"generated"
        cache=parent/"display"
        if any(p.is_symlink() or (hasattr(p,"is_junction") and p.is_junction()) for p in (parent,cache)):
            raise ValueError("Unsafe display cache link")
        dest=cache/(sha256(data).hexdigest()+".bmp")
        if dest.is_symlink():
            raise ValueError("Unsafe rendered image link")
        if not dest.exists() and len(managed_files(cache))>=2*CACHE_KEEP:
            raise OSError("Display cache full after failed applications; restore OS wallpaper and clear generated cache")
        try:
            valid=read_bmp(dest)==data
        except (OSError,ValueError):
            valid=False
        with CachePreparation() as preparation:
            if not valid:
                preparation.write(dest,data)
            if before_apply is not None:
                before_apply()
            preparation.retain()
            self.adapter(dest)
        # Only after successful application; leave previous data on failure.
        try:
            candidates=sorted((p for p in managed_files(cache) if p!=dest),
                              key=lambda p:p.stat().st_mtime_ns,reverse=True)
            for old in candidates[CACHE_KEEP-1:]:
                try:
                    # A hash-shaped name alone is not proof of managed content.
                    # Preserve unknown/damaged files and any non-verified bytes.
                    if sha256(read_bmp(old)).hexdigest()+".bmp"==old.name:
                        old.unlink()
                except (OSError,ValueError):
                    pass
        except OSError:
            pass
