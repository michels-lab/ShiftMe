"""Set Windows DPI awareness before creating any Tk window.

Tk 8.6 uses system-wide font scaling and pixel-sized image elements. System
awareness avoids Windows bitmap upscaling on the launch display without
pretending that a live mixed-DPI transition has already been validated.
"""
import ctypes
import os

def enable_dpi_awareness():
    if os.name != "nt":
        return "not-windows"
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        set_awareness = shcore.SetProcessDpiAwareness
        set_awareness.argtypes = (ctypes.c_int,)
        set_awareness.restype = ctypes.c_long
        set_awareness(1)  # PROCESS_SYSTEM_DPI_AWARE, before Tk/any HWND
        get_awareness = shcore.GetProcessDpiAwareness
        get_awareness.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))
        get_awareness.restype = ctypes.c_long
        mode = ctypes.c_int()
        if get_awareness(None, ctypes.byref(mode)) == 0:
            return {0:"unaware",1:"system",2:"per-monitor"}.get(mode.value,"unknown")
    except (OSError, AttributeError):
        pass
    try:
        user = ctypes.WinDLL("user32", use_last_error=True)
        user.SetProcessDPIAware()
        return "system" if user.IsProcessDPIAware() else "unaware"
    except (OSError, AttributeError):
        return "unknown"

def invalidate_window_tree(window_id):
    """Invalidate and deliver paint for the entire mapped Windows HWND tree."""
    if os.name!="nt":
        return
    from ctypes import wintypes
    try:
        user=ctypes.WinDLL("user32",use_last_error=True)
        user.GetAncestor.argtypes=(wintypes.HWND,wintypes.UINT)
        user.GetAncestor.restype=wintypes.HWND
        user.RedrawWindow.argtypes=(wintypes.HWND,ctypes.c_void_p,ctypes.c_void_p,wintypes.UINT)
        user.RedrawWindow.restype=wintypes.BOOL
        hwnd=user.GetAncestor(window_id,2) or window_id  # GA_ROOT
        # Resize can copy old client pixels into newly exposed regions. Erase
        # those regions and deliver WM_PAINT to every child after layout settles.
        # No Tk.update(), nested event loop or repeated drag-time repaint.
        user.RedrawWindow(hwnd,None,None,0x0001|0x0004|0x0080|0x0100|0x0400)
    except (OSError,AttributeError):
        pass
