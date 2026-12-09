"""Windows wallpaper adapter. Importing does not alter system state."""
import ctypes
import os
from pathlib import Path

def apply_wallpaper(path):
    if os.name != "nt":
        raise RuntimeError("Wallpaper changes require Windows")
    path = Path(path).resolve(strict=True)
    from ctypes import wintypes
    spi = ctypes.WinDLL("user32", use_last_error=True).SystemParametersInfoW
    spi.argtypes = (wintypes.UINT, wintypes.UINT, wintypes.LPCWSTR, wintypes.UINT)
    spi.restype = wintypes.BOOL
    if not spi(0x0014, 0, str(path), 0x01 | 0x02):
        raise OSError(ctypes.get_last_error(), "Windows rejected the wallpaper")
