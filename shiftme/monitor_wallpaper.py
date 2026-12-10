"""Per-monitor Windows wallpaper, without changing global placement or registry."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import os
import re
from .core import read_bmp
from .display import render, bounded_size
from .render_cache import CachePreparation

MAX_MONITORS=8
MAX_BATCH_BYTES=256*1024*1024
MAX_CACHE_FILES=32
MANAGED=re.compile(r"[0-9a-f]{64}\.bmp\Z")
ALL_MODES={"fit_all":"fit","fill_all":"fill"}

@dataclass(frozen=True)
class Monitor:
    device: str
    rect: tuple
    @property
    def size(self):
        return self.rect[2]-self.rect[0],self.rect[3]-self.rect[1]

def topology(monitors):
    rows=tuple(sorted(monitors,key=lambda item:item.device))
    if not 1<=len(rows)<=MAX_MONITORS or len({m.device for m in rows})!=len(rows):
        raise ValueError("Unsupported or ambiguous monitor count")
    for m in rows:
        if not isinstance(m.device,str) or not m.device or len(m.device)>4096 or len(m.rect)!=4 or any(type(x) is not int for x in m.rect):
            raise ValueError("Invalid monitor identity or geometry")
        if min(m.size)<1 or max(m.size)>32768:
            raise ValueError("Invalid monitor dimensions")
    return rows

def canonical_path(value):
    # Resolve DOS short names, device prefixes and directory aliases, not
    # merely case/relative spelling. Active cache protection must match these.
    return os.path.normcase(str(Path(value).resolve(strict=True)))

def same_path(a,b):
    if not a or not b:
        return False
    try:
        return os.path.samefile(a,b)
    except OSError:
        return False

def safe_folder(folder):
    if folder.is_symlink() or (hasattr(folder,"is_junction") and folder.is_junction()):
        raise ValueError("Unsafe monitor cache directory")
    return folder

def restorable(backend,rows):
    status=backend.status()
    # DSW_ENABLED=1, DSW_SLIDESHOW=2, DSW_DISABLED_BY_REMOTE_SESSION=4.
    if status!=1:
        raise ValueError("Per-monitor mode requires enabled static Windows wallpaper; slideshow or remote-session state is unsupported")
    position=backend.position()
    # Don't silently change the global OS policy. These policies preserve aspect
    # for pre-rendered same-ratio images, even when their size is bounded.
    if position not in (2,3,4):
        raise ValueError("Choose Stretch, Fit or Fill in Windows wallpaper settings before using per-monitor mode")
    previous={m.device:backend.wallpaper(m.device) for m in rows}
    if any(not isinstance(v,str) or not v or not Path(v).is_file() for v in previous.values()):
        raise ValueError("Previous wallpaper is not restorable; no monitor was changed")
    return previous,position

class MonitorAdapter:
    def __init__(self,root,backend):
        self.root=Path(root)
        self.backend=backend

    def monitors(self):
        with self.backend() as desktop:
            return topology(desktop.monitors())

    def diagnostics(self):
        """Read geometry, policy and restorable state without changing wallpaper."""
        with self.backend() as desktop:
            rows=topology(desktop.monitors())
            status,position=desktop.status(),desktop.position()
            # Do not read image bytes or expose the returned wallpaper paths.
            if status!=1:
                reason="not-static"
            elif position not in (2,3,4):
                reason="unsupported-position"
            elif any(not isinstance(v,str) or not v or not Path(v).is_file()
                     for v in (desktop.wallpaper(m.device) for m in rows)):
                reason="not-restorable"
            else:
                reason="ready"
            if topology(desktop.monitors())!=rows or desktop.status()!=status or desktop.position()!=position:
                raise ValueError("Monitor configuration changed during inspection")
            return {"screens":[{"width":m.size[0],"height":m.size[1],
                                "x":m.rect[0],"y":m.rect[1]} for m in rows],
                    "windows_status":status,"windows_position":position,"per_monitor":reason}

    def apply(self,source,mode,*,before_apply=None):
        if mode not in ALL_MODES:
            raise ValueError("Invalid per-monitor mode")
        raw=read_bmp(source)
        with CachePreparation() as preparation, self.backend() as desktop:
            rows=topology(desktop.monitors())
            previous,position=restorable(desktop,rows)
            # Bound total output before creating any cache files or OS writes.
            sizes={bounded_size(m.size) for m in rows}
            if sum(((w*3+3)&~3)*h+54 for w,h in sizes)>MAX_BATCH_BYTES:
                raise ValueError("Monitor render batch exceeds memory limit")
            cache=safe_folder(safe_folder(self.root/"generated")/"per-monitor")
            cache.mkdir(parents=True,exist_ok=True)
            targets={}
            for size in sizes:
                data=render(raw,size,ALL_MODES[mode])
                dest=cache/(sha256(data).hexdigest()+".bmp")
                if dest.is_symlink() or (dest.exists() and not dest.is_file()):
                    raise ValueError("Unsafe monitor cache file")
                if not dest.exists() and len([p for p in cache.iterdir() if MANAGED.fullmatch(p.name)])>=MAX_CACHE_FILES:
                    raise OSError("Monitor cache full; preserve active images and review generated files")
                try:
                    valid=read_bmp(dest)==data
                except (OSError,ValueError):
                    valid=False
                if not valid:
                    # If Windows already uses this path, never overwrite a corrupt
                    # active file while preparing a different application.
                    if any(same_path(v,str(dest)) for v in previous.values()):
                        raise ValueError("Active monitor cache file is damaged")
                    preparation.write(dest,data)
                targets[size]=dest.resolve(strict=True)
            plan={m.device:targets[bounded_size(m.size)] for m in rows}
            if topology(desktop.monitors())!=rows or desktop.position()!=position or desktop.status()!=1:
                raise ValueError("Monitor topology or Windows wallpaper mode changed during preparation")
            if any(not same_path(desktop.wallpaper(device),old) for device,old in previous.items()):
                raise ValueError("Windows wallpaper changed during preparation")
            # The whole multi-monitor transaction is noncancellable after
            # this boundary; a partial failure still follows normal rollback.
            if before_apply is not None:
                before_apply()
            preparation.retain()
            attempted=[]
            try:
                for device,path in plan.items():
                    attempted.append(device)
                    desktop.set_wallpaper(device,str(path))
                    if not same_path(desktop.wallpaper(device),str(path)):
                        raise OSError("Monitor wallpaper readback mismatch")
                if topology(desktop.monitors())!=rows or desktop.position()!=position or desktop.status()!=1:
                    raise OSError("Monitor topology or Windows wallpaper mode changed during application")
                if any(not same_path(desktop.wallpaper(device),str(path)) for device,path in plan.items()):
                    raise OSError("Final per-monitor readback mismatch")
            except Exception as error:
                failures=[]
                # Restore even the last attempted monitor: setters can mutate
                # before reporting an error. Never touch an unattempted monitor.
                for device in reversed(attempted):
                    try:
                        desktop.set_wallpaper(device,previous[device])
                        if not same_path(desktop.wallpaper(device),previous[device]):
                            raise OSError("Restore readback mismatch")
                    except Exception:
                        failures.append(device)
                if failures:
                    raise OSError("Per-monitor application failed; rollback incomplete for "+str(len(failures))+" monitor(s). Previous cache retained.") from error
                raise OSError("Per-monitor application failed; prior wallpapers restored.") from error
            # Only after complete success: keep current and previous images and
            # prune older verified generated cache, never unknown/user files.
            try:
                protected={canonical_path(v) for v in [*previous.values(),*map(str,plan.values())]}
                for old in cache.iterdir():
                    if (not MANAGED.fullmatch(old.name) or old.is_symlink() or not old.is_file()
                            or canonical_path(old) in protected):
                        continue
                    try:
                        if sha256(read_bmp(old)).hexdigest()+".bmp"==old.name:
                            old.unlink()
                    except (OSError,ValueError):
                        pass
            except OSError:
                pass
            return plan

@contextmanager
def native_desktop():
    """IDesktopWallpaper on the calling thread; no global policy writes."""
    if os.name!="nt":
        raise RuntimeError("Per-monitor wallpaper requires Windows")
    import ctypes as c
    from ctypes import wintypes as w
    from uuid import UUID
    ole=c.WinDLL("ole32",use_last_error=True)
    class GUID(c.Structure):
        _fields_=[("data1",c.c_uint32),("data2",c.c_uint16),("data3",c.c_uint16),("data4",c.c_ubyte*8)]
    def guid(value):
        return GUID.from_buffer_copy(UUID(value).bytes_le)
    def bind(name,args,result):
        fn=getattr(ole,name); fn.argtypes=args; fn.restype=result; return fn
    init=bind("CoInitializeEx",(c.c_void_p,w.DWORD),c.c_int32)
    uninit=bind("CoUninitialize",(),None)
    create=bind("CoCreateInstance",(c.POINTER(GUID),c.c_void_p,w.DWORD,c.POINTER(GUID),c.POINTER(c.c_void_p)),c.c_int32)
    free=bind("CoTaskMemFree",(c.c_void_p,),None)
    def check(hr):
        if hr<0:
            raise OSError("Windows desktop wallpaper HRESULT 0x%08X"%(hr&0xffffffff))
    hr=init(None,2)
    initialized=hr in (0,1)
    if not initialized and (hr&0xffffffff)!=0x80010106:
        check(hr)
    pointer=c.c_void_p()
    try:
        clsid=guid("C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD")
        iid=guid("B92B56A9-8B55-4E14-9A89-0199BBB6F93B")
        check(create(c.byref(clsid),None,23,c.byref(iid),c.byref(pointer)))
        if not pointer:
            raise OSError("Windows desktop wallpaper interface unavailable")
        vtable=c.cast(pointer,c.POINTER(c.POINTER(c.c_void_p))).contents
        def method(slot,result,*args):
            return c.WINFUNCTYPE(result,c.c_void_p,*args)(vtable[slot])
        def string(slot,*args):
            result=c.c_void_p()
            try:
                check(method(slot,c.c_int32,*[t for t,v in args],c.POINTER(c.c_void_p))(pointer,*[v for t,v in args],c.byref(result)))
                return c.wstring_at(result) if result else ""
            finally:
                if result: free(result)
        def number(slot):
            value=w.UINT()
            check(method(slot,c.c_int32,c.POINTER(w.UINT))(pointer,c.byref(value)))
            return value.value
        class Desktop:
            def monitors(self):
                count=number(6)
                if not 1<=count<=MAX_MONITORS:
                    raise ValueError("Unsupported Windows monitor count")
                out=[]
                for index in range(count):
                    device=string(5,(w.UINT,index))
                    rect=w.RECT()
                    check(method(7,c.c_int32,w.LPCWSTR,c.POINTER(w.RECT))(pointer,device,c.byref(rect)))
                    out.append(Monitor(device,(rect.left,rect.top,rect.right,rect.bottom)))
                return out
            def wallpaper(self,device):
                return string(4,(w.LPCWSTR,device))
            def set_wallpaper(self,device,path):
                check(method(3,c.c_int32,w.LPCWSTR,w.LPCWSTR)(pointer,device,path))
            def position(self):
                return number(11)
            def status(self):
                return number(17)
        yield Desktop()
    finally:
        if pointer:
            vtable=c.cast(pointer,c.POINTER(c.POINTER(c.c_void_p))).contents
            c.WINFUNCTYPE(w.ULONG,c.c_void_p)(vtable[2])(pointer)
        if initialized: uninit()
