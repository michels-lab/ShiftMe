"""Windows installer coordination; normal process owns a named presence mutex."""
from contextlib import contextmanager
import os
from .locking import exclusive

APP_MUTEX = r"Local\MichelLab.ShiftMe.InstallGuard.v1"

@contextmanager
def installer_presence():
    if os.name != "nt":
        yield
        return
    import ctypes as c
    from ctypes import wintypes as w
    kernel=c.WinDLL("kernel32",use_last_error=True)
    create=kernel.CreateMutexW
    create.argtypes=(c.c_void_p,w.BOOL,w.LPCWSTR)
    create.restype=w.HANDLE
    close=kernel.CloseHandle
    close.argtypes=(w.HANDLE,)
    close.restype=w.BOOL
    handle=create(None,False,APP_MUTEX)
    if not handle:
        raise c.WinError(c.get_last_error())
    try:
        yield
    finally:
        close(handle)

def remove_owned_startup(root, startup):
    """Called by the uninstaller before removing executable files."""
    if startup is None:
        raise RuntimeError("Requires the normal packaged Windows executable")
    with exclusive(root/"app.lock"):
        state=startup.state()
        if state=="on":
            startup.set_enabled(False)
            return "removed"
        if state=="conflict":
            return "foreign-preserved"
        if state=="off":
            return "absent"
        raise RuntimeError("Unknown startup state")
