"""Per-monitor Windows wallpaper, without changing global placement or registry."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import os
import re
from .desktop_guard import DesktopConflict, PreparationConflict, file_stamp, local_wallpaper_path
from .core import read_bmp
from .display import render, bounded_size
from .render_cache import CachePreparation,verified_target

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
    if not local_wallpaper_path(a) or not local_wallpaper_path(b):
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
    if any(not isinstance(v,str) or not local_wallpaper_path(v) or not Path(v).is_file() for v in previous.values()):
        raise ValueError("Previous wallpaper is not restorable; no monitor was changed")
    return previous,position

def snapshot_desktop(desktop):
    rows=topology(desktop.monitors())
    previous,position=restorable(desktop,rows)
    return rows,position,previous,{d:file_stamp(p) for d,p in previous.items()}


def check_desktop(desktop,rows,position,expected,stamps):
    try:
        if topology(desktop.monitors())!=rows or desktop.position()!=position or desktop.status()!=1:
            raise DesktopConflict("Monitor topology or Windows wallpaper mode changed")
        for device,path in expected.items():
            if not same_path(desktop.wallpaper(device),path) or file_stamp(path)!=stamps[device]:
                raise DesktopConflict("Windows wallpaper changed during application")
    except DesktopConflict:
        raise
    except (ValueError,OSError) as exc:
        raise DesktopConflict("Could not reconfirm desktop state") from exc


def restore_attempted(desktop,rows,position,previous,originals,plan,targets,attempted):
    """Only restore an unchanged monitor still showing our own attempted image.

    A failed setter can have changed Windows before returning an error. An
    observed previous path can also be a stale readback, so reassert it only
    when its file identity is still the one captured before rendering.
    """
    failed=set()
    geometry={row.device:row for row in rows}
    def restorable_now(device):
        connected=topology(desktop.monitors())
        if (geometry[device] not in connected or desktop.status()!=1
                or desktop.position()!=position or file_stamp(previous[device])!=originals[device]):
            raise OSError("Restoration preconditions changed")
    for device in reversed(attempted):
        try:
            restorable_now(device)
            current=desktop.wallpaper(device)
            if not same_path(current,previous[device]) and not (
                    same_path(current,plan[device]) and file_stamp(plan[device])==targets[device]):
                raise OSError("Preserve external wallpaper selection")
            desktop.set_wallpaper(device,previous[device])
        except Exception:
            failed.add(device)
    # A later restore can disturb an earlier one. Verify the final group.
    for device in attempted:
        try:
            restorable_now(device)
            if not same_path(desktop.wallpaper(device),previous[device]):
                failed.add(device)
        except Exception:
            failed.add(device)
    return len(failed)


class MonitorAdapter:
    def __init__(self,root,backend):
        self.root=Path(root)
        self.backend=backend

    def monitors(self):
        with self.backend() as desktop:
            return topology(desktop.monitors())

    def snapshot(self):
        with self.backend() as desktop:
            return snapshot_desktop(desktop)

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
            elif any(not isinstance(v,str) or not local_wallpaper_path(v) or not Path(v).is_file()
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
        return self.apply_bitmap(read_bmp(source),mode,before_apply=before_apply)

    def apply_bitmap(self,raw,mode,*,before_apply=None,baseline=None):
        if mode not in ALL_MODES:
            raise ValueError("Invalid per-monitor mode")
        with CachePreparation() as preparation, self.backend() as desktop:
            rows,position,previous,originals=baseline if baseline is not None else snapshot_desktop(desktop)
            if baseline is not None:
                check_desktop(desktop,rows,position,previous,originals)
            # Bound total output before creating any cache files or OS writes.
            sizes={bounded_size(m.size) for m in rows}
            if sum(((w*3+3)&~3)*h+54 for w,h in sizes)>MAX_BATCH_BYTES:
                raise ValueError("Monitor render batch exceeds memory limit")
            cache=safe_folder(safe_folder(self.root/"generated")/"per-monitor")
            cache.mkdir(parents=True,exist_ok=True)
            targets={}
            rendered_stamps={}
            for size in sizes:
                data=render(raw,size,ALL_MODES[mode])
                dest=verified_target(cache,data,preparation,limit=MAX_CACHE_FILES)
                targets[size]=dest.resolve(strict=True)
                rendered_stamps[size]=file_stamp(dest)
            plan={m.device:targets[bounded_size(m.size)] for m in rows}
            try:
                check_desktop(desktop,rows,position,previous,originals)
            except DesktopConflict as exc:
                raise PreparationConflict(str(exc)) from exc
            target_stamps={m.device:rendered_stamps[bounded_size(m.size)] for m in rows}
            # The whole multi-monitor transaction is noncancellable after
            # this boundary; a partial failure still follows normal rollback.
            if before_apply is not None:
                before_apply()
            preparation.retain()
            attempted=[]
            expected=dict(previous)
            stamps=dict(originals)
            try:
                for device,path in plan.items():
                    # Check both written and pending displays at each boundary.
                    check_desktop(desktop,rows,position,expected,stamps)
                    if file_stamp(path)!=target_stamps[device] or file_stamp(previous[device])!=originals[device]:
                        raise DesktopConflict("Wallpaper file changed before application")
                    attempted.append(device)
                    desktop.set_wallpaper(device,str(path))
                    expected[device]=path
                    stamps[device]=target_stamps[device]
                check_desktop(desktop,rows,position,expected,stamps)
            except Exception as error:
                if not attempted:
                    raise DesktopConflict("Desktop changed before application; no monitor was changed by ShiftMe.") from error
                failures=restore_attempted(desktop,rows,position,previous,originals,plan,target_stamps,attempted)
                if failures:
                    raise DesktopConflict("Per-monitor application failed; rollback incomplete for "+str(failures)+" monitor(s). Previous cache retained.") from error
                # Even a complete rollback of attempted displays says nothing
                # about untouched screens when a native setter failed.
                if not isinstance(error,DesktopConflict):
                    check_desktop(desktop,rows,position,previous,originals)
                failure=DesktopConflict if isinstance(error,DesktopConflict) else OSError
                raise failure("Per-monitor application failed; prior wallpapers restored.") from error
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
                            check_desktop(desktop,rows,position,expected,stamps)
                            old.unlink()
                    except (OSError,ValueError):
                        break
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
