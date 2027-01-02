"""Initial native window placement inside the usable desktop, not taskbar."""
from dataclasses import dataclass
import os


@dataclass(frozen=True)
class WorkArea:
    x:int
    y:int
    width:int
    height:int


def fit_window(area,preferred,minimum=(650,650),decoration=(24,64)):
    """Return client geometry; reserve room for native caption and border."""
    available_w=max(1,area.width-decoration[0])
    available_h=max(1,area.height-decoration[1])
    w=min(max(minimum[0],preferred[0]),available_w)
    h=min(max(minimum[1],preferred[1]),available_h)
    x=area.x+max(0,(area.width-w-decoration[0])//2)
    y=area.y+max(0,(area.height-h-decoration[1])//2)
    return w,h,x,y


def primary_work_area(window):
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes
        box=wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030,0,ctypes.byref(box),0):
            if box.right>box.left and box.bottom>box.top:
                return WorkArea(box.left,box.top,box.right-box.left,box.bottom-box.top)
    return WorkArea(0,0,window.winfo_screenwidth(),window.winfo_screenheight())


def initial_geometry(window,preferred,minimum):
    w,h,x,y=fit_window(primary_work_area(window),preferred,minimum)
    window.minsize(min(minimum[0],w),min(minimum[1],h))
    # Tk negative positioning means offset from far edge; primary work area
    # uses nonnegative coordinates. Keep fallback placement in that space.
    window.geometry(f"{w}x{h}+{max(0,x)}+{max(0,y)}")
    return w,h
