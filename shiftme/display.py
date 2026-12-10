"""Bounded primary-screen image adaptation; no original or registry mutation."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from PIL import Image, ImageOps
from .core import MAX_IMAGE, bmp_info, read_bmp
from .render_cache import (CachePreparation,safe_generated_cache,
    verified_target,prune_after_success,managed_files)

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

class DisplayAdapter:
    def __init__(self, root, adapter, size):
        self.root=Path(root)
        self.adapter=adapter
        self.size=size
    def apply(self,path,mode,*,size=None,before_apply=None):
        # Legacy/headless path adapter; production uses apply_bitmap below.
        if mode=="system":
            if before_apply is not None:
                before_apply()
            self.adapter(path)
            return
        return self.apply_bitmap(read_bmp(path),mode,size=size,before_apply=before_apply)

    def apply_bitmap(self,raw,mode,*,size=None,before_apply=None):
        bmp_info(raw)
        if mode=="system":
            data=raw
            cache=safe_generated_cache(self.root,"verified")
        else:
            data=render(raw,self.size() if size is None else size,mode)
            cache=safe_generated_cache(self.root,"display")
        with CachePreparation() as preparation:
            dest=verified_target(cache,data,preparation,limit=2*CACHE_KEEP)
            if before_apply is not None:
                before_apply()
            preparation.retain()
            self.adapter(dest)
        prune_after_success(cache,dest,CACHE_KEEP)
        return dest
