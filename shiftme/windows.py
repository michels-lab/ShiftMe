"""Windows wallpaper API; explicit application and readback, never changes on import."""
import ctypes
import os
from pathlib import Path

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

def apply_wallpaper(path):
    path=Path(path).resolve(strict=True)
    set_wallpaper(str(path))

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
