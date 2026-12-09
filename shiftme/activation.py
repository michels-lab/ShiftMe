"""Single-instance activation: a local, profile-scoped event carries only 'show'."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import os
import time

def event_name(root):
    key=os.path.normcase(str(Path(root).resolve()))
    return r"Local\MichelLab.ShiftMe.Show."+sha256(key.encode("utf-8")).hexdigest()

class EventAPI:
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c=c
        kernel=c.WinDLL("kernel32",use_last_error=True)
        def bind(name,types,result):
            fn=getattr(kernel,name); fn.argtypes=types; fn.restype=result
            return fn
        self.create=bind("CreateEventW",(c.c_void_p,w.BOOL,w.BOOL,w.LPCWSTR),w.HANDLE)
        self.open=bind("OpenEventW",(w.DWORD,w.BOOL,w.LPCWSTR),w.HANDLE)
        self.set=bind("SetEvent",(w.HANDLE,),w.BOOL)
        self.wait=bind("WaitForSingleObject",(w.HANDLE,w.DWORD),w.DWORD)
        self.close=bind("CloseHandle",(w.HANDLE,),w.BOOL)
    def error(self):
        return self.c.WinError(self.c.get_last_error())

@contextmanager
def activation_receiver(root):
    api=EventAPI()
    handle=api.create(None,False,False,event_name(root))
    if not handle:
        raise api.error()
    try:
        def poll():
            result=api.wait(handle,0)
            if result==0:
                return True
            if result==258:
                return False
            raise api.error()
        yield poll
    finally:
        api.close(handle)

def notify_existing(root,show=True,seconds=2):
    api=EventAPI()
    deadline=time.monotonic()+seconds
    while True:
        handle=api.open(0x0002,False,event_name(root))
        if handle:
            try:
                if show and not api.set(handle):
                    raise api.error()
                return True
            finally:
                api.close(handle)
        if api.c.get_last_error()!=2:
            raise api.error()
        if time.monotonic()>=deadline:
            return False
        time.sleep(.05)
