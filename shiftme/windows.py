"""Windows wallpaper API; explicit application and readback, never changes on import."""
import ctypes
import os
import time
from pathlib import Path
from PIL import Image,ImageChops
from .core import MAX_IMAGE
from .desktop_guard import DesktopConflict

READBACK_SECONDS=5
READBACK_INTERVAL=.1
MAX_COMPARE_PIXELS=24_000_000

def _spi():
    if os.name!="nt":
        raise RuntimeError("Wallpaper changes require Windows")
    from ctypes import wintypes
    call=ctypes.WinDLL("user32",use_last_error=True).SystemParametersInfoW
    call.argtypes=(wintypes.UINT,wintypes.UINT,ctypes.c_void_p,wintypes.UINT)
    call.restype=wintypes.BOOL
    return call

def get_wallpaper():
    spi=_spi()
    buffer=ctypes.create_unicode_buffer(32768)
    if not spi(0x0073,len(buffer),ctypes.cast(buffer,ctypes.c_void_p),0):
        raise OSError(ctypes.get_last_error(),"Windows wallpaper readback failed")
    return buffer.value

def wallpaper_matches(expected,observed):
    """Accept an OS-reported source path or bounded exact RGB equality."""
    if not observed:
        return False
    expected=Path(expected)
    # Reject remote/device namespaces before any filesystem call, including
    # samefile. An OS-returned UNC path can block on network resolution.
    spelling=str(observed).replace("/","\\")
    if spelling.startswith("\\\\"):
        local_extended=spelling.startswith("\\\\?\\") and len(spelling)>6 and spelling[4].isalpha() and spelling[5:7]==":\\"
        if not local_extended:
            return False
    candidate=Path(observed)
    try:
        if os.path.samefile(expected,candidate):
            return True
        # Windows can transcode/copy a wallpaper to a different local file.
        # Avoid opening arbitrary remote paths or oversized images.
        if not candidate.is_file() or candidate.stat().st_size>MAX_IMAGE or expected.stat().st_size>MAX_IMAGE:
            return False
        with Image.open(expected) as source,Image.open(candidate) as current:
            if source.size!=current.size or source.width*source.height>MAX_COMPARE_PIXELS:
                return False
            return ImageChops.difference(source.convert("RGB"),current.convert("RGB")).getbbox() is None
    except (OSError,ValueError,Image.DecompressionBombError):
        return False

def confirm_wallpaper(path,*,readback=None,clock=None,sleep=None):
    """Bound the asynchronous Windows cache readback; no second OS mutation."""
    readback=get_wallpaper if readback is None else readback
    clock=time.monotonic if clock is None else clock
    sleep=time.sleep if sleep is None else sleep
    deadline=clock()+READBACK_SECONDS
    while True:
        try:
            if wallpaper_matches(path,readback()):
                return
        except OSError:
            # Transient readback failure is not a confirmed application.
            pass
        remaining=deadline-clock()
        if remaining<=0:
            raise DesktopConflict("Windows did not confirm the requested wallpaper; the desktop may have changed.")
        sleep(min(READBACK_INTERVAL,remaining))

def apply_wallpaper(path):
    path=Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("Expected a wallpaper file")
    set_wallpaper(str(path))
    confirm_wallpaper(path)

def set_wallpaper(path):
    """Empty path is supported to restore an originally blank desktop."""
    if not isinstance(path,str) or "\0" in path:
        raise ValueError("Invalid wallpaper path")
    spi=_spi()
    buffer=ctypes.create_unicode_buffer(path)
    if not spi(0x0014,0,ctypes.cast(buffer,ctypes.c_void_p),0x01|0x02):
        raise OSError(ctypes.get_last_error(),"Windows rejected the wallpaper")

def primary_display_size():
    if os.name!="nt":
        raise RuntimeError("Display metrics require Windows")
    from ctypes import wintypes
    metrics=ctypes.WinDLL("user32",use_last_error=True).GetSystemMetrics
    metrics.argtypes=(ctypes.c_int,)
    metrics.restype=ctypes.c_int
    w,h=metrics(0),metrics(1)
    if w<1 or h<1:
        raise OSError("Primary display metrics unavailable")
    return w,h
