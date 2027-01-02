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

def invalidate_window_tree(window_id,*,erase=True):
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
        flags=0x0001|0x0080|0x0100|0x0400
        flags|=0x0004 if erase else 0x0020  # RDW_ERASE / RDW_NOERASE
        user.RedrawWindow(hwnd,None,None,flags)
    except (OSError,AttributeError):
        pass


def _native_frame(window):
    """Resolve the actual top-level wrapper, not an inner Tk child HWND."""
    from ctypes import wintypes
    user=ctypes.WinDLL("user32",use_last_error=True)
    user.GetAncestor.argtypes=(wintypes.HWND,wintypes.UINT)
    user.GetAncestor.restype=wintypes.HWND
    raw=int(str(window.wm_frame()),0)
    return user.GetAncestor(raw,2) or raw

def native_presentation(window):
    """Return actual Windows cloak and layered style for runtime regression."""
    if os.name!="nt":
        return None
    return native_presentation_hwnd(_native_frame(window))

def native_presentation_hwnd(hwnd):
    """Read the real native style of an existing top-level HWND."""
    if os.name!="nt":
        return None
    from ctypes import wintypes
    user=ctypes.WinDLL("user32",use_last_error=True)
    getstyle=user.GetWindowLongW
    getstyle.argtypes=(wintypes.HWND,ctypes.c_int)
    getstyle.restype=ctypes.c_long
    dwm=ctypes.WinDLL("dwmapi",use_last_error=True)
    get=dwm.DwmGetWindowAttribute
    get.argtypes=(wintypes.HWND,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD)
    get.restype=ctypes.c_long
    state=wintypes.DWORD()
    hr=get(hwnd,14,ctypes.byref(state),ctypes.sizeof(state))  # DWMWA_CLOAKED
    return {"layered":bool(getstyle(hwnd,-20)&0x80000),
            "cloaked":state.value if hr==0 else None}

def cloak_dashboard(window,hidden):
    """Keep the HWND opaque and composed while hiding it from the desktop.

    Windows 10/11 DWM supports DWMWA_CLOAK independently of WS_EX_LAYERED.
    Unsupported/failed calls are explicit so the caller can choose a safe
    normal opaque presentation, rather than leaving a hidden dashboard.
    """
    if os.name!="nt":
        return False
    from ctypes import wintypes
    try:
        dwm=ctypes.WinDLL("dwmapi",use_last_error=True)
        set_attr=dwm.DwmSetWindowAttribute
        set_attr.argtypes=(wintypes.HWND,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD)
        set_attr.restype=ctypes.c_long
        value=wintypes.BOOL(bool(hidden))
        if set_attr(_native_frame(window),13,ctypes.byref(value),ctypes.sizeof(value))!=0:
            return False
        state=native_presentation(window)
        # A successful set is enough to require an explicit release even
        # if a subsequent DWM query is temporarily unavailable.
        return state["cloaked"] is None or bool(state["cloaked"]&1)==bool(hidden)
    except (OSError,AttributeError,ValueError):
        return False

def flush_compositor():
    """One presentation fence at startup, not an artificial sleep or poll."""
    if os.name=="nt":
        try:
            fn=ctypes.WinDLL("dwmapi").DwmFlush
            fn.argtypes=()
            fn.restype=ctypes.c_long
            return fn()==0
        except (OSError,AttributeError):
            return False
    return False
