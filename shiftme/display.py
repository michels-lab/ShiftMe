"""Bounded primary-screen image adaptation; no original or registry mutation."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from PIL import Image, ImageOps
from .desktop_guard import DesktopConflict, primary_snapshot, file_stamp
from .core import MAX_IMAGE, bmp_info, read_bmp
from .art import fit_dimensions,encode_ppm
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

def adapt_rgb(rgb,target,mode):
    """One framing policy for the applied bitmap and all monitor previews."""
    if mode=="fit":
        return ImageOps.pad(rgb,target,method=Image.Resampling.LANCZOS,color=(0,0,0))
    if mode=="fill":
        return ImageOps.fit(rgb,target,method=Image.Resampling.LANCZOS)
    raise ValueError("Expected fit or fill")

def render(data, size, mode):
    if mode not in ("fit","fill"):
        raise ValueError("Expected fit or fill")
    bmp_info(data)
    target=bounded_size(size)
    with Image.open(BytesIO(data),formats=["BMP"]) as source:
        rgb=source.convert("RGB")
        result=adapt_rgb(rgb,target,mode)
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

def framed_preview_ppm(data,size,mode,width,height):
    """Render the actual display aspect directly into the current preview well.

    Wallpaper writes retain the existing full-resolution render path. Here the
    source decodes once and the preview avoids the fixed 560px intermediate
    BMP, which previously remained blurry even in a larger well.
    """
    bmp_info(data)
    w,h=bounded_size(size)
    target=fit_dimensions(w,h,min(width,1350),min(height,660),upscale=True)
    with Image.open(BytesIO(data),formats=["BMP"]) as source:
        with adapt_rgb(source,target,mode) as framed:
            return encode_ppm(framed)


class DisplayAdapter:
    def __init__(self, root, adapter, size, *, readback=None):
        self.readback=readback
        self.root=Path(root)
        self.adapter=adapter
        self.size=size
    def snapshot(self):
        return primary_snapshot(self.readback) if self.readback is not None else None

    def apply(self,path,mode,*,size=None,before_apply=None):
        # Legacy/headless path adapter; production uses apply_bitmap below.
        if mode=="system":
            if before_apply is not None:
                before_apply()
            self.adapter(path)
            return
        return self.apply_bitmap(read_bmp(path),mode,size=size,before_apply=before_apply)

    def apply_bitmap(self,raw,mode,*,size=None,before_apply=None,baseline=None):
        if baseline is None:
            baseline=self.snapshot()
        bmp_info(raw)
        if mode=="system":
            data=raw
            cache=safe_generated_cache(self.root,"verified")
        else:
            data=render(raw,self.size() if size is None else size,mode)
            cache=safe_generated_cache(self.root,"display")
        with CachePreparation() as preparation:
            dest=verified_target(cache,data,preparation,limit=2*CACHE_KEEP)
            identity=file_stamp(dest)
            if before_apply is not None:
                before_apply()
            if self.readback is not None:
                try:
                    observed=self.snapshot()
                except OSError as exc:
                    raise DesktopConflict("Windows wallpaper cannot be rechecked") from exc
                if observed!=baseline:
                    raise DesktopConflict("Windows wallpaper changed during preparation")
            if dest.is_symlink() or file_stamp(dest)!=identity:
                raise DesktopConflict("Prepared image changed before application")
            preparation.retain()
            try:
                self.adapter(dest)
            except DesktopConflict:
                raise
            except OSError as exc:
                # Native setters may report an error after a mutation. Only
                # retry if the exact pre-operation selection still survives.
                if self.readback is not None:
                    try:
                        unchanged=self.snapshot()==baseline
                    except OSError:
                        unchanged=False
                    if not unchanged:
                        raise DesktopConflict("Wallpaper setter failed; desktop state is uncertain") from exc
                raise
        previous=baseline[0] if baseline else None
        if self.readback is None:
            prune_after_success(cache,dest,CACHE_KEEP)
        else:
            # Capture the post-apply identity and abort cleanup if the user or
            # Windows changes it. Protect the previous image even if it is old.
            try:
                observed=self.snapshot()
                if observed==baseline:
                    return dest
                protected=(previous, observed[0])
                prune_after_success(cache,dest,CACHE_KEEP,
                    protected=protected, validate=lambda:self.snapshot()==observed)
            except OSError:
                pass
        return dest
