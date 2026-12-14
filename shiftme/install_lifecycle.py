"""Windows installer coordination; normal process owns a named presence mutex."""
from contextlib import contextmanager
import os
from .locking import exclusive, BusyError

APP_MUTEX = r"Local\MichelLab.ShiftMe.InstallGuard.v1"
SETUP_MUTEX = r"Local\MichelLab.ShiftMe.SetupGuard.v1"


class SetupBusyError(BusyError):
    """Setup owns its installer-side lifetime guard."""


def setup_active():
    if os.name != "nt":
        return False
    import ctypes as c
    from ctypes import wintypes as w
    kernel=c.WinDLL("kernel32",use_last_error=True)
    open_mutex=kernel.OpenMutexW
    open_mutex.argtypes=(w.DWORD,w.BOOL,w.LPCWSTR)
    open_mutex.restype=w.HANDLE
    close=kernel.CloseHandle
    close.argtypes=(w.HANDLE,); close.restype=w.BOOL
    handle=open_mutex(0x00100000,False,SETUP_MUTEX)
    if handle:
        close(handle)
        return True
    error=c.get_last_error()
    if error==2:
        return False
    if error==5:
        return True  # fail closed if a guard cannot be opened
    raise c.WinError(error)


@contextmanager
def installer_presence():
    if os.name != "nt":
        yield
        return
    if setup_active():
        raise SetupBusyError("ShiftMe se está instalando. Vuelve a abrirlo al terminar.")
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
        # Recheck after advertising app presence to fence concurrent startup.
        if setup_active():
            raise SetupBusyError("ShiftMe se está instalando. Vuelve a abrirlo al terminar.")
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
