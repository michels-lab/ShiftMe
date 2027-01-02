"""Capture actual windows of the normal packaged executable on an isolated CI desktop."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil
import zipfile
import tempfile
import time
from PIL import Image, ImageChops, ImageGrab, ImageStat
from tools.windows_profile_continuity import exercise_profile,fingerprint
from tools.windows_packaged_startup import exercise_startup
from tools.workspace_pixels import workspace_painted,stable_frame
from shiftme.dpi import native_presentation_hwnd

if os.name != "nt":
    raise SystemExit("Windows host required")
user=ctypes.WinDLL("user32",use_last_error=True)
kernel32=ctypes.WinDLL("kernel32",use_last_error=True)
user.AttachThreadInput.argtypes=(wintypes.DWORD,wintypes.DWORD,wintypes.BOOL)
user.AttachThreadInput.restype=wintypes.BOOL
kernel32.GetCurrentThreadId.restype=wintypes.DWORD
user.SetProcessDPIAware()
ENUM=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
user.EnumWindows.argtypes=(ENUM,wintypes.LPARAM)
user.EnumWindows.restype=wintypes.BOOL
user.GetWindowThreadProcessId.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.DWORD))
user.GetWindowThreadProcessId.restype=wintypes.DWORD
user.GetWindowTextW.argtypes=(wintypes.HWND,wintypes.LPWSTR,ctypes.c_int)
user.GetWindowTextW.restype=ctypes.c_int
user.IsWindowVisible.argtypes=(wintypes.HWND,)
user.IsWindowVisible.restype=wintypes.BOOL
user.GetWindowRect.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.RECT))
user.GetWindowRect.restype=wintypes.BOOL
user.GetClientRect.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.RECT))
user.GetClientRect.restype=wintypes.BOOL
user.ClientToScreen.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.POINT))
user.ClientToScreen.restype=wintypes.BOOL
user.SetWindowPos.argtypes=(wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT)
user.SetWindowPos.restype=wintypes.BOOL
user.SetForegroundWindow.argtypes=(wintypes.HWND,)
user.SetForegroundWindow.restype=wintypes.BOOL
user.GetForegroundWindow.restype=wintypes.HWND
user.PostMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
user.PostMessageW.restype=wintypes.BOOL
user.SetCursorPos.argtypes=(ctypes.c_int,ctypes.c_int)
user.SetCursorPos.restype=wintypes.BOOL
user.mouse_event.argtypes=(wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,ctypes.c_size_t)
user.mouse_event.restype=None

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        while chunk:=f.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def title(hwnd):
    buf=ctypes.create_unicode_buffer(512)
    user.GetWindowTextW(hwnd,buf,len(buf))
    return buf.value

def find_window(pid,name,visible=True):
    matches=[]
    @ENUM
    def visit(hwnd,_):
        owner=wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
        if owner.value==pid and (not visible or user.IsWindowVisible(hwnd)) and title(hwnd)==name:
            matches.append(hwnd)
        return True
    user.EnumWindows(visit,0)
    if len(matches)>1:
        raise RuntimeError("Ambiguous window title within candidate process")
    return matches[0] if matches else None

def wait_window(process,name,seconds=30):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if process.poll() is not None:
            raise RuntimeError(f"Packaged process exited: {process.returncode}")
        hwnd=find_window(process.pid,name)
        if hwnd:
            return hwnd
        time.sleep(.2)
    raise RuntimeError("Expected real window not visible: "+name)

def rect(hwnd):
    if not hwnd or not user.IsWindow(hwnd):
        raise RuntimeError("Target window was closed before geometry could be read")
    box=wintypes.RECT()
    if not user.GetWindowRect(hwnd,ctypes.byref(box)):
        raise ctypes.WinError(ctypes.get_last_error())
    return box.left,box.top,box.right,box.bottom

def activate(hwnd):
    """Use a verified real window title bar if Windows rejects a foreground request."""
    user.WindowFromPoint.argtypes=(wintypes.POINT,)
    user.WindowFromPoint.restype=wintypes.HWND
    user.GetAncestor.argtypes=(wintypes.HWND,wintypes.UINT)
    user.GetAncestor.restype=wintypes.HWND
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        if not hwnd or not user.IsWindow(hwnd):
            raise RuntimeError("Candidate window closed while waiting for foreground")
        user.SetForegroundWindow(hwnd)
        time.sleep(.2)
        if user.GetForegroundWindow()==hwnd:
            # SetFocus/SetActiveWindow are thread-affine. Attach the runner's
            # input queue to Tk's queue before focusing the real toplevel;
            # without this, keybd_event can reach a stale child and the
            # screenshot still shows the Home workspace.
            target_thread=user.GetWindowThreadProcessId(hwnd,None)
            current_thread=kernel32.GetCurrentThreadId()
            attached=user.AttachThreadInput(current_thread,target_thread,True)
            try:
                user.SetActiveWindow(hwnd)
                user.SetFocus(hwnd)
            finally:
                if attached:
                    user.AttachThreadInput(current_thread,target_thread,False)
            return
        left,top,right,bottom=rect(hwnd)
        point=wintypes.POINT(left+min(80,(right-left)//2),top+16)
        hit=user.WindowFromPoint(point)
        # Never click another process or a covered target.
        if hit and user.GetAncestor(hit,2)==hwnd and user.SetCursorPos(point.x,point.y):
            user.mouse_event(0x0002,0,0,0,0)
            user.mouse_event(0x0004,0,0,0,0)
            time.sleep(.2)
            if user.GetForegroundWindow()==hwnd:
                return
        time.sleep(.2)
    raise RuntimeError(f"Candidate window not foreground: {title(hwnd)}; refusing screenshot")


def position_home(hwnd,width,height):
    """Respect actual work area: the taskbar must never cover the captured controls."""
    area=wintypes.RECT()
    if not user.SystemParametersInfoW(0x0030,0,ctypes.byref(area),0):
        raise RuntimeError("Cannot read Windows work area")
    w=min(width,area.right-area.left-16)
    h=min(height,area.bottom-area.top-10)
    if w<660 or h<680:
        raise RuntimeError("Hosted work area too small for supported viewport")
    if not user.SetWindowPos(hwnd,None,area.left+8,area.top+5,w,h,0x0040):
        raise RuntimeError("Cannot place candidate in work area")


class WorkspacePaintPending(RuntimeError):
    pass


def record_native_geometry(hwnd,box,out,surface,viewport):
    """Independent Win32 geometry evidence, without changing the product."""
    user.EnumChildWindows.argtypes=(wintypes.HWND,ENUM,wintypes.LPARAM)
    user.EnumChildWindows.restype=wintypes.BOOL
    user.GetClassNameW.argtypes=(wintypes.HWND,wintypes.LPWSTR,ctypes.c_int)
    user.GetClassNameW.restype=ctypes.c_int
    children=[]
    @ENUM
    def visit(child,_):
        if user.IsWindowVisible(child):
            name=ctypes.create_unicode_buffer(128)
            user.GetClassNameW(child,name,len(name))
            try:
                left,top,right,bottom=rect(child)
                children.append({"class":name.value,"bounds":[left-box[0],top-box[1],right-box[0],bottom-box[1]]})
            except (OSError,RuntimeError):
                pass
        return True
    user.EnumChildWindows(hwnd,visit,0)
    (out/f"native-geometry-{surface}-{viewport}.json").write_text(
        json.dumps({"window_size":[box[2]-box[0],box[3]-box[1]],"visible_children":children},indent=2),
        encoding="utf-8")
    return children


def client_capture_bounds(hwnd,outer):
    """Use actual client coordinates, not invisible resize borders or desktop."""
    client=wintypes.RECT()
    origin=wintypes.POINT()
    if not user.GetClientRect(hwnd,ctypes.byref(client)) or not user.ClientToScreen(hwnd,ctypes.byref(origin)):
        raise RuntimeError("Cannot read native client bounds")
    x,y=origin.x-outer[0],origin.y-outer[1]
    return x,y,x+client.right-client.left,y+client.bottom-client.top


def screen_frame(box):
    # Wait for the compositor's next presentation; do not repaint or alter the
    # candidate. GDI capture before this fence may observe stale copied pixels.
    dwm=ctypes.WinDLL("dwmapi")
    result=dwm.DwmFlush()
    if result!=0:
        raise RuntimeError(f"Windows compositor fence failed: {result}")
    return ImageGrab.grab(bbox=box).convert("RGB")


def capture(hwnd,out,surface,viewport,artifact_digest):
    if not hwnd or not user.IsWindow(hwnd):
        raise RuntimeError(f"{surface} window closed before screenshot capture")
    if user.GetForegroundWindow()!=hwnd:
        activate(hwnd)
    if not user.IsWindow(hwnd):
        raise RuntimeError(f"{surface} window closed during screenshot activation")
    box=rect(hwnd)
    if box[0]<0 or box[1]<0 or box[2]>user.GetSystemMetrics(0) or box[3]>user.GetSystemMetrics(1):
        raise RuntimeError("Candidate window clipped by display")
    workspace=surface in ("home","schedule","library","about") and viewport in ("compact","wide")
    image=screen_frame(box) if workspace else ImageGrab.grab(bbox=box).convert("RGB")
    if workspace:
        # Observe normal product paint, never force a test-only redraw. A
        # stable but incomplete frame is not accepted as a real workspace.
        client_box=client_capture_bounds(hwnd,box)
        last=None; preceding=None; deadline=time.monotonic()+10; reason="no stable frame"
        while time.monotonic()<deadline:
            if user.GetForegroundWindow()!=hwnd or rect(hwnd)!=box:
                raise RuntimeError("Candidate workspace lost foreground or moved during capture")
            reason=workspace_painted(image,surface)
            if reason is None and last is not None and stable_frame(last,image,client_box):
                break
            preceding=last
            last=image if reason is None else None
            time.sleep(.25)
            image=screen_frame(box)
        else:
            image.save(out/("unverified-"+surface+"-"+viewport+".png"))
            record_native_geometry(hwnd,box,out,surface,viewport)
            # Independent window-specific diagnostic only, never accepted
            # instead of the actual foreground screen or used to retry it.
            try:
                ImageGrab.grab(window=hwnd).convert("RGB").save(out/("diagnostic-window-"+surface+"-"+viewport+".png"))
            except OSError as exc:
                print("WINDOW_CAPTURE_DIAGNOSTIC_UNAVAILABLE",surface,viewport,str(exc),flush=True)
            if preceding is not None:
                preceding.save(out/("prior-unverified-"+surface+"-"+viewport+".png"))
                client_delta=max(ImageStat.Stat(ImageChops.difference(preceding.crop(client_box),image.crop(client_box))).mean)
                print("UNSTABLE_CLIENT_DELTA",surface,viewport,client_box,client_delta,flush=True)
            raise WorkspacePaintPending(reason or "Workspace client never reached stable pixels")
        children=record_native_geometry(hwnd,box,out,surface,viewport)
        if surface=="home":
            overflow=[child["bounds"] for child in children if child["bounds"][2]>image.width or child["bounds"][3]>image.height or min(child["bounds"][:2])<0]
            if overflow:
                image.save(out/("unverified-"+surface+"-"+viewport+".png"))
                raise WorkspacePaintPending(f"Home native child geometry outside viewport: {overflow}")
    if image.width<250 or image.height<100 or max(ImageStat.Stat(image).stddev)<8:
        raise RuntimeError("Nontrivial real UI image required")
    dest=out/(surface+"-"+viewport+".png")
    image.save(dest)
    return {"surface":surface,"viewport":viewport,"path":dest.name,"sha256":sha(dest),"width":image.width,"height":image.height,"capture_method":"running-desktop-app","platform":"desktop","candidate_artifact_sha256":artifact_digest}

def observe_startup(process,out,viewport,artifact_digest,seconds=45):
    """Capture a real branded startup while normal startup work runs.

    No artificial application delay. If work completes before observation,
    report an explicit missed capture rather than photographing Home as splash.
    """
    from shiftme.splash import TITLE
    end=time.monotonic()+seconds
    invalid=None
    while time.monotonic()<end:
        if process.poll() is not None:
            raise RuntimeError("Candidate exited during startup")
        hwnd=find_window(process.pid,TITLE)
        if hwnd and user.GetForegroundWindow()==hwnd:
            try:
                box=rect(hwnd)
                shot=screen_frame(box)
                if title(hwnd)==TITLE and user.GetForegroundWindow()==hwnd:
                    reason=workspace_painted(shot,"splash")
                    if reason is None:
                        dest=out/("splash-"+viewport+".png")
                        shot.save(dest)
                        return {"surface":"splash","viewport":viewport,"path":dest.name,
                                "sha256":sha(dest),"width":shot.width,"height":shot.height,
                                "capture_method":"running-desktop-app","platform":"desktop",
                                "candidate_artifact_sha256":artifact_digest}
                    invalid=reason
                    shot.save(out/("unverified-splash-"+viewport+".png"))
            except (OSError,RuntimeError):
                pass
        if find_window(process.pid,"ShiftMe"):
            if invalid is not None:
                raise RuntimeError("Observed splash never rendered its identity: "+invalid)
            print("SPLASH_CAPTURE_MISSED: normal startup completed before foreground capture",flush=True)
            return None
        time.sleep(.02)
    raise RuntimeError("Startup did not reach dashboard or complete visible splash: "+str(invalid))



def process_memory_snapshot(pid):
    """Read actual hosted process counters, without changing the process."""
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[
            (name,ctypes.c_size_t) for name in (
                "PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage","PrivateUsage")]
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    psapi=ctypes.WinDLL("psapi",use_last_error=True)
    kernel.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    psapi.GetProcessMemoryInfo.argtypes=(wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD)
    psapi.GetProcessMemoryInfo.restype=wintypes.BOOL
    handle=kernel.OpenProcess(0x1000|0x0010,False,pid)
    if not handle:
        return {"status":"unavailable"}
    try:
        row=Counters();row.cb=ctypes.sizeof(row)
        if not psapi.GetProcessMemoryInfo(handle,ctypes.byref(row),row.cb):
            return {"status":"unavailable"}
        return {"status":"observed","working_set_mib":round(row.WorkingSetSize/1048576,2),
                "peak_working_set_mib":round(row.PeakWorkingSetSize/1048576,2),
                "private_mib":round(row.PrivateUsage/1048576,2)}
    finally:
        kernel.CloseHandle(handle)


def observe_dashboard_reveal(process,out,viewport,artifact_digest,started,seconds=45):
    """Capture the first observed normal foreground frame before test actions.

    No activation, resize, redraw or retry until a prettier image appears.
    If the runner never grants foreground, distinguish unavailable evidence
    from a blank foreground preview. A compositor fence is not first-pixel timing.
    """
    from shiftme.splash import TITLE
    deadline=time.monotonic()+seconds
    home=None
    foreground_deadline=None
    while time.monotonic()<deadline:
        if process.poll() is not None:
            raise RuntimeError("Candidate exited before normal dashboard")
        home=find_window(process.pid,"ShiftMe")
        if home and not find_window(process.pid,TITLE):
            if foreground_deadline is None:
                foreground_deadline=time.monotonic()+3
            if user.GetForegroundWindow()==home:
                box=rect(home)
                image=screen_frame(box)
                w,h=image.size
                central=image.crop((round(w*.30),round(h*.43),round(w*.70),round(h*.68)))
                variance=max(ImageStat.Stat(central).stddev)
                dest=out/("first-observed-home-"+viewport+".png")
                image.save(dest)
                metrics={"status":"observed","viewport":viewport,"path":dest.name,
                         "sha256":sha(dest),"candidate_artifact_sha256":artifact_digest,
                         "launch_to_observation_ms":round((time.perf_counter()-started)*1000,2),
                         "preview_region_stddev":round(variance,2),
                         "memory":process_memory_snapshot(process.pid),
                         "presentation":native_presentation_hwnd(home),
                         "scope":"first observed foreground compositor frame; synthetic hosted fixture"}
                (out/("first-observed-home-"+viewport+".json")).write_text(
                    json.dumps(metrics,indent=2)+"\n",encoding="utf-8")
                print("FIRST_OBSERVED_DASHBOARD",json.dumps(metrics),flush=True)
                # The hosted fixture has a real nonuniform Horizon/custom
                # scene; an empty central well is not a successful first frame.
                if metrics["presentation"]["layered"] or metrics["presentation"]["cloaked"]:
                    raise RuntimeError("Dashboard exposed in unexpected native presentation mode")
                if variance<6:
                    raise RuntimeError("First observed dashboard preview is blank")
                reason=workspace_painted(image,"home")
                if reason is not None:
                    raise RuntimeError("First observed dashboard has incomplete controls: "+reason)
                return home,metrics
            if time.monotonic()>=foreground_deadline:
                metrics={"status":"foreground-not-observed","viewport":viewport,
                         "memory":process_memory_snapshot(process.pid)}
                print("FIRST_OBSERVED_DASHBOARD",json.dumps(metrics),flush=True)
                return home,metrics
        time.sleep(.02)
    raise RuntimeError("Normal dashboard not observed")

def observe_restored_home(hwnd,began,out,viewport,artifact_digest,cycle,seconds=5):
    """Observe actual restored content without forcing a repaint or focus.

    Timing ends at the compositor capture, not at completion of the pixel
    analysis or PNG save. No foreground evidence is distinct from a failure.
    """
    deadline=began+seconds
    attempts=0
    first_ms=None
    last=None
    reason=None
    incomplete_reasons={}
    first_incomplete=None
    while time.perf_counter()<deadline:
        if not user.IsWindow(hwnd):
            raise RuntimeError("Candidate closed during restore observation")
        if user.GetForegroundWindow()!=hwnd or user.IsIconic(hwnd):
            time.sleep(.02)
            continue
        box=rect(hwnd)
        if box[0]<0 or box[1]<0 or box[2]>user.GetSystemMetrics(0) or box[3]>user.GetSystemMetrics(1):
            time.sleep(.02)
            continue
        image=screen_frame(box)
        sampled=round((time.perf_counter()-began)*1000,2)
        if user.GetForegroundWindow()!=hwnd or rect(hwnd)!=box:
            continue
        attempts+=1
        if first_ms is None:
            first_ms=sampled
        w,h=image.size
        central=image.crop((round(w*.30),round(h*.43),round(w*.70),round(h*.68)))
        variance=max(ImageStat.Stat(central).stddev)
        reason=workspace_painted(image,"home") or ("blank preview" if variance<6 else None)
        last=image
        if reason is None:
            dest=out/f"restore-home-{viewport}-{cycle}.png"
            image.save(dest)
            return {"cycle":cycle,"status":"observed","first_capture_ms":first_ms,
                    "first_complete_ms":sampled,"incomplete_frames":attempts-1,
                    "incomplete_reasons":incomplete_reasons,"first_incomplete":first_incomplete,
                    "presentation":native_presentation_hwnd(hwnd),
                    "path":dest.name,"sha256":sha(dest),
                    "candidate_artifact_sha256":artifact_digest}
        incomplete_reasons[reason]=incomplete_reasons.get(reason,0)+1
        if first_incomplete is None:
            # Preserve the first failing real frame rather than just a later
            # successful capture. This is a disposable hosted test profile.
            first_path=out/f"first-incomplete-restore-{viewport}-{cycle}.png"
            image.save(first_path)
            first_incomplete={"path":first_path.name,"sha256":sha(first_path),
                              "ms":sampled,"reason":reason}
        time.sleep(.02)
    if last is None:
        return {"cycle":cycle,"status":"foreground-not-observed",
                "candidate_artifact_sha256":artifact_digest}
    dest=out/f"unverified-restore-home-{viewport}-{cycle}.png"
    last.save(dest)
    metrics={"cycle":cycle,"status":"incomplete","first_capture_ms":first_ms,
             "incomplete_frames":attempts,"reason":reason,
             "incomplete_reasons":incomplete_reasons,"first_incomplete":first_incomplete,"path":dest.name,
             "sha256":sha(dest),"candidate_artifact_sha256":artifact_digest}
    print("RESTORED_HOME",json.dumps(metrics),flush=True)
    raise RuntimeError("Restored foreground Home never painted completely: "+str(reason))


def exercise_window_restore(hwnd,out=None,viewport=None,artifact_digest=None):
    """Measure real minimize/restore transitions; not a physical latency claim."""
    user.ShowWindow.argtypes=(wintypes.HWND,ctypes.c_int)
    user.IsIconic.argtypes=(wintypes.HWND,)
    user.IsIconic.restype=wintypes.BOOL
    user.GetWindowDpiAwarenessContext.argtypes=(wintypes.HWND,)
    user.GetWindowDpiAwarenessContext.restype=ctypes.c_void_p
    user.GetAwarenessFromDpiAwarenessContext.argtypes=(ctypes.c_void_p,)
    user.GetAwarenessFromDpiAwarenessContext.restype=ctypes.c_int
    user.GetDpiForWindow.argtypes=(wintypes.HWND,)
    user.GetDpiForWindow.restype=wintypes.UINT
    awareness=user.GetAwarenessFromDpiAwarenessContext(user.GetWindowDpiAwarenessContext(hwnd))
    if awareness not in (1,2):
        raise RuntimeError("Candidate window is DPI-unaware")
    samples=[]
    painted=[]
    defects=[]
    # Include a short minimize, a settled minimize and a longer suspension.
    # A passing later frame does not excuse erased controls on the first one.
    for cycle,dwell in enumerate((.2,1.0,3.0),1):
        user.ShowWindow(hwnd,6)  # SW_MINIMIZE
        if not user.IsIconic(hwnd):
            raise RuntimeError("Native window did not minimize")
        # Let the compositor present the minimized state before starting the
        # restore measurement. This is a test delay, never an app delay.
        time.sleep(dwell)
        began=time.perf_counter()
        user.ShowWindow(hwnd,9)  # SW_RESTORE
        while user.IsIconic(hwnd) and time.perf_counter()-began<5:
            time.sleep(.01)
        if user.IsIconic(hwnd) or not user.IsWindowVisible(hwnd):
            raise RuntimeError("Native window did not restore")
        samples.append(round((time.perf_counter()-began)*1000,2))
        if out is not None:
            row=observe_restored_home(hwnd,began,out,viewport,artifact_digest,cycle)
            row["minimized_dwell_ms"]=round(dwell*1000)
            if row["status"]!="observed":
                defects.append(f"cycle {cycle}: foreground evidence unavailable")
            else:
                erased=sum(count for reason,count in row["incomplete_reasons"].items()
                           if "erased native controls" in reason)
                paint_gap=round(row["first_complete_ms"]-row["first_capture_ms"],2)
                row["erased_control_frames"]=erased
                row["paint_gap_ms"]=paint_gap
                row["paint_budget_ms"]=500
                if erased:
                    defects.append(f"cycle {cycle}: {erased} erased-control frames")
                if paint_gap>500:
                    defects.append(f"cycle {cycle}: {paint_gap} ms incomplete after first foreground capture")
            painted.append(row)
            print("RESTORED_HOME",json.dumps(row),flush=True)
        time.sleep(.1)
    if defects:
        # Preserve all cycles in the job log and screenshots, then block
        # release instead of accepting eventual repaint within five seconds.
        raise RuntimeError("RESTORE_QUALITY_GATE_FAILED: "+"; ".join(defects))
    user.IsZoomed.argtypes=(wintypes.HWND,)
    user.IsZoomed.restype=wintypes.BOOL
    user.ShowWindow(hwnd,3)  # SW_MAXIMIZE
    if not user.IsZoomed(hwnd):
        raise RuntimeError("Native window did not maximize")
    time.sleep(.2)
    user.ShowWindow(hwnd,9)
    if user.IsZoomed(hwnd) or user.IsIconic(hwnd):
        raise RuntimeError("Native window did not return from maximize")
    return {"maximized_restored":True,"dpi_awareness":awareness,"window_dpi":user.GetDpiForWindow(hwnd),
            "restore_window_state_ms":samples,"restore_foreground_frames":painted,
            "scope":"native window state and first observed complete foreground frame; hosted fixture, not physical or first-pixel latency"}


def capture_navigation(home,out,viewport,artifact_digest,home_shot):
    """Exercise actual schedule/library navigation and verify distinct pixels."""
    activate(home)
    keyboard=user.keybd_event
    keyboard.argtypes=(wintypes.BYTE,wintypes.BYTE,wintypes.DWORD,ctypes.c_size_t)
    keyboard.restype=None
    def page(key):
        activate(home)
        keyboard(0x11,0,0,0)
        keyboard(key,0,0,0)
        keyboard(key,0,2,0)
        keyboard(0x11,0,2,0)
    shots=[]
    previous=home_shot
    for key,surface in ((0x32,"schedule"),(0x33,"library")):
        # A hosted Windows desktop can deliver the first accelerator before
        # Tk has finished mapping/focusing the new top-level. Observe the
        # actual rendered workspace, not a fixed sleep or key delivery alone.
        # Reissue the idempotent navigation at most once; retain the original
        # pixel-change threshold and fail if the workspace never changes.
        with Image.open(out/previous["path"]) as before_file:
            before=before_file.convert("RGB")
        changed=False
        paint_failure=None
        for attempt in range(2):
            page(key)
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                time.sleep(.25)
                try:
                    shot=capture(home,out,surface,viewport,artifact_digest)
                except WorkspacePaintPending as exc:
                    paint_failure=str(exc)
                    print("WORKSPACE_PAINT_PENDING",surface,viewport,paint_failure,flush=True)
                    break
                paint_failure=None
                with Image.open(out/shot["path"]) as after:
                    delta=ImageChops.difference(before,after.convert("RGB"))
                    changed=max(ImageStat.Stat(delta).mean)>=4
                if changed:
                    break
            if changed:
                break
            print("NAVIGATION_INPUT_RETRY",surface,viewport,attempt+1,flush=True)
        if not changed:
            if paint_failure:
                raise WorkspacePaintPending(surface+" did not produce verified stable control regions: "+paint_failure)
            raise RuntimeError(surface+" navigation did not visibly change the workspace")
        shots.append(shot)
        previous=shot
    page(0x31)
    time.sleep(.8)
    return shots


def open_about(process,home):
    # Click the actual visible header button. The UI must expose the real About dialog.
    activate(home)
    box=wintypes.RECT()
    origin=wintypes.POINT(0,0)
    if not user.GetClientRect(home,ctypes.byref(box)) or not user.ClientToScreen(home,ctypes.byref(origin)):
        raise RuntimeError("Cannot locate actual client area")
    if not user.SetCursorPos(origin.x+box.right-55,origin.y+33):
        raise RuntimeError("Cannot reach About button")
    user.mouse_event(0x0002,0,0,0,0)
    user.mouse_event(0x0004,0,0,0,0)
    return wait_window(process,"Acerca de ShiftMe",10)


def exercise_included_world(exe,profile,out,artifact_digest):
    """Select an installed collection through the real normal desktop UI.

    Use a separate disposable profile. Verify every original byte of the
    selected world and assert that browsing did not save/activate a theme.
    """
    from shiftme.personal_worlds import receipt
    from shiftme.core import load_settings
    from shiftme.library import originals, library_health
    root=profile/"ShiftMe"
    before=load_settings(root)
    rows=receipt(exe.parent/"_internal"/"personal-worlds")
    row=rows[0]
    process=subprocess.Popen([str(exe)],cwd=exe.parent,env={**os.environ,"LOCALAPPDATA":str(profile)})
    keyboard=user.keybd_event
    keyboard.argtypes=(wintypes.BYTE,wintypes.BYTE,wintypes.DWORD,ctypes.c_size_t)
    keyboard.restype=None
    def key(code,modifier=None):
        if modifier: keyboard(modifier,0,0,0)
        keyboard(code,0,0,0); keyboard(code,0,2,0)
        if modifier: keyboard(modifier,0,2,0)
        time.sleep(.3)
    try:
        home=wait_window(process,"ShiftMe",45)
        position_home(home,840,740)
        activate(home)
        time.sleep(.8)
        key(0x42,0x11)  # Ctrl+B: visual browser
        browser=wait_window(process,"Mundos incluidos",15)
        activate(browser)
        # Capture the still-open browser exactly once. Ctrl+Enter can destroy its
        # HWND immediately after selection; never reuse that handle in a polling loop.
        if load_settings(root)!=before or any(t.id!="horizon" for t in library_health(root)[0]):
            raise RuntimeError("Read-only world browsing modified the profile")
        browser_shot=capture(browser,out,"world-browser","wide",artifact_digest)
        key(0x0D,0x11) # Ctrl+Enter: only a verified world can be chosen
        deadline=time.monotonic()+45
        while time.monotonic()<deadline and find_window(process.pid,"Mundos incluidos"):
            if load_settings(root)!=before or any(t.id!="horizon" for t in library_health(root)[0]):
                raise RuntimeError("Read-only world browsing modified the profile")
            time.sleep(.2)
        if find_window(process.pid,"Mundos incluidos"):
            raise RuntimeError("Verified world browser did not confirm")
        end=time.monotonic()+100
        ident=None
        while time.monotonic()<end:
            if process.poll() is not None: raise RuntimeError("App exited during included world selection")
            # Only a complete immutable publication has a readable manifest.
            try:
                matches=[t.id for t in library_health(root)[0] if t.name==row["name"]]
                if len(matches)==1: ident=matches[0]; break
            except (OSError,ValueError): pass
            time.sleep(.4)
        if ident is None: raise RuntimeError("Installed world was not selected through the gallery")
        name,images=originals(root,ident)
        if name!=row["name"] or {p:hashlib.sha256(data).hexdigest() for p,data in images.items()}!=row["phases"]:
            raise RuntimeError("Selected installed world original bytes differ")
        if load_settings(root)!=before:
            raise RuntimeError("Browsing installed world changed saved settings")
        # Let the UI finish the verified archive transaction and preview draw.
        end=time.monotonic()+25
        while time.monotonic()<end and find_window(process.pid,"Operación de respaldo ShiftMe"):
            time.sleep(.2)
        time.sleep(2)
        shot=capture(home,out,"included-gallery","wide",artifact_digest)
        if not user.PostMessageW(home,0x0010,0,0) or process.wait(timeout=90)!=0:
            raise RuntimeError("Included-world gallery did not exit cleanly")
        print("INCLUDED_WORLD_SELECTION_PASS",name,len(images),flush=True)
        return {"included_collections":len(rows),"name":name,"originals_verified":len(images),"settings_preserved":True,"browser_read_only":True,"browser_screenshot":browser_shot,"screenshot":shot}
    finally:
        if process.poll() is None:
            process.kill(); process.wait(timeout=10)


def exercise_gallery(exe,profile,out,artifact_digest):
    """Capture real editor windows opened via ordinary foreground accelerators."""
    before=fingerprint(profile/"ShiftMe")
    env={**os.environ,"LOCALAPPDATA":str(profile)}
    process=subprocess.Popen([str(exe)],cwd=exe.parent,env=env)
    results=[]
    try:
        home=wait_window(process,"ShiftMe")
        keyboard=user.keybd_event
        keyboard.argtypes=(wintypes.BYTE,wintypes.BYTE,wintypes.DWORD,ctypes.c_size_t)
        keyboard.restype=None
        for key,stage in ((0x4e,"new"),(0x44,"duplicate")):
            activate(home)
            keyboard(0x11,0,0,0)
            keyboard(key,0,0,0)
            keyboard(key,0,2,0)
            keyboard(0x11,0,2,0)
            dialog=wait_window(process,"Colección de ShiftMe",15)
            if not user.SetWindowPos(dialog,None,10,10,720,530,0x0040):
                raise RuntimeError("Cannot place gallery editor")
            time.sleep(.4)
            results.append(capture(dialog,out,"gallery-editor",stage,artifact_digest))
            user.PostMessageW(dialog,0x0010,0,0)
            end=time.monotonic()+5
            while find_window(process.pid,"Colección de ShiftMe") and time.monotonic()<end:
                time.sleep(.1)
            if find_window(process.pid,"Colección de ShiftMe"):
                raise RuntimeError("Editor did not cancel")
        if not user.PostMessageW(home,0x0010,0,0) or process.wait(timeout=30)!=0:
            raise RuntimeError("Gallery app did not exit")
        if fingerprint(profile/"ShiftMe")!=before:
            raise RuntimeError("Cancelled gallery changed permanent data")
        return results
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


def exercise_derived_repair(exe,profile,out,artifact_digest):
    """Real packaged startup recovery on a disposable paused profile."""
    from shiftme.core import load_settings
    from shiftme.library import originals,library_health
    root=profile/"ShiftMe"
    expected=load_settings(root)
    if expected.automatic or expected.theme=="horizon":
        raise RuntimeError("Repair fixture must be paused with a custom collection")
    before=fingerprint(root)
    name,images=originals(root,expected.theme)
    target=root/"themes"/expected.theme/"noon.bmp"
    target.write_bytes(b"synthetic damaged derived image")
    env={**os.environ,"LOCALAPPDATA":str(profile)}
    process=subprocess.Popen([str(exe)],cwd=exe.parent,env=env)
    try:
        prompt=wait_window(process,"Reparación de ShiftMe",30)
        result=capture(prompt,out,"derived-repair","consent",artifact_digest)
        # Native Win32 MessageBox Yes (IDYES); no real owner profile involved.
        if not user.PostMessageW(prompt,0x0111,6,0):
            raise RuntimeError("Could not confirm synthetic repair")
        home=wait_window(process,"ShiftMe",30)
        if not user.PostMessageW(home,0x0010,0,0) or process.wait(timeout=30)!=0:
            raise RuntimeError("Repaired app did not exit")
        if fingerprint(root)!=before or load_settings(root)!=expected:
            raise RuntimeError("Repair did not preserve original profile identity and bytes")
        if originals(root,expected.theme)!=(name,images) or library_health(root)[1]:
            raise RuntimeError("Repaired collection not valid")
        evidence=root/"recovery"/"derived"/expected.theme
        if not any(p.read_bytes()==b"synthetic damaged derived image" for p in evidence.glob("*.bmp")):
            raise RuntimeError("Damaged evidence not preserved")
        return {"capture":result,"originals_preserved":True,"id_preserved":True,"damaged_bytes_preserved":True,"automatic":False}
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)

def exercise_missing_primary(exe,profile,out,artifact_digest):
    """Actual extracted EXE: historical generation is the only settings copy."""
    from shiftme.art import scene
    from shiftme.core import PHASES,Settings,Schedule,save_settings,load_settings
    from shiftme.library import create_theme,originals
    from shiftme.snapshots import create_generation
    root=profile/"ShiftMe"
    images={p:scene(p,32,18) for p in PHASES}
    ident=create_theme(root,"Missing primary fixture",images)
    expected=Settings(Schedule(("00:25","05:05","08:10","12:10","18:20","22:05")),ident,True,"fit")
    save_settings(root,expected)
    create_generation(root)
    (root/"settings.json").unlink()
    before=fingerprint(root)
    env={**os.environ,"LOCALAPPDATA":str(profile)}
    process=subprocess.Popen([str(exe)],cwd=exe.parent,env=env)
    try:
        prompt=wait_window(process,"Recuperación de biblioteca",30)
        if (root/"settings.json").exists() or find_window(process.pid,"ShiftMe"):
            raise RuntimeError("Missing primary was silently reset before consent")
        result=capture(prompt,out,"generation-recovery","consent",artifact_digest)
        if not user.PostMessageW(prompt,0x0111,6,0):
            raise RuntimeError("Could not confirm synthetic generation recovery")
        home=wait_window(process,"ShiftMe",30)
        state=load_settings(root)
        if state.automatic or state.schedule!=expected.schedule or state.display_mode!=expected.display_mode:
            raise RuntimeError("Recovered schedule/mode or paused state differs")
        if originals(root,ident)!=("Missing primary fixture",images) or originals(root,state.theme)[1]!=images:
            raise RuntimeError("Original collection or recovered copy was lost")
        after=fingerprint(root)
        if any(after.get(key)!=value for key,value in before.items()):
            raise RuntimeError("Recovery changed surviving permanent bytes")
        if not user.PostMessageW(home,0x0010,0,0) or process.wait(timeout=30)!=0:
            raise RuntimeError("Recovered packaged app did not close")
        return {"capture":result,"consent_required":True,"originals_preserved":True,"automatic":False}
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--exe",required=True,type=Path)
    cli.add_argument("--out",required=True,type=Path)
    args=cli.parse_args()
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise SystemExit("Only isolated GitHub-hosted QA is supported")
    source=os.environ.get("CANDIDATE_SHA",os.environ.get("GITHUB_SHA",""))
    if len(source)!=40 or any(x not in "0123456789abcdef" for x in source):
        raise ValueError("Missing source identity")
    from tools.build_windows_setup import verify_source
    from tools.distribution_integrity import verify as verify_distribution
    verify_source(source)
    exe=args.exe.resolve(strict=True)
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    bundle=[]
    for p in sorted(exe.parent.rglob("*")):
        if p.is_file():
            bundle.append({"path":p.relative_to(exe.parent).as_posix(),"sha256":sha(p),"bytes":p.stat().st_size})
    if len(bundle)<2:
        raise RuntimeError("Missing packaged dependencies")
    distribution=verify_distribution(exe.parent,bundle)
    evidence={"distribution_integrity":distribution,"schema":"shiftme-packaged-launch-v1","source_commit":source,"executable_sha256":sha(exe),"bundle":bundle,"screenshots":[],"acceptance":"internal packaged launch only; installer/identity/owner acceptance pending"}
    with tempfile.TemporaryDirectory(prefix="shiftme-packaged-profile-") as tmp:
        stage=Path(tmp)
        archive=Path(shutil.make_archive(str(stage/"ShiftMe-candidate"),"zip",root_dir=exe.parent))
        artifact_digest=sha(archive)
        extracted=stage/"package"
        with zipfile.ZipFile(archive) as z:
            z.extractall(extracted)  # locally generated archive from candidate only
        actual=[{"path":p.relative_to(extracted).as_posix(),"sha256":sha(p),"bytes":p.stat().st_size}
                for p in sorted(extracted.rglob("*")) if p.is_file()]
        if actual!=bundle:
            raise RuntimeError("Extracted package differs from built candidate")
        if verify_distribution(extracted,actual)!=distribution:
            raise RuntimeError("Extracted distribution evidence differs from build")
        print("EXACT_PORTABLE_DISTRIBUTION_PASS",distribution["notice_count"],flush=True)
        packaged_exe=extracted/exe.name
        if sha(packaged_exe)!=evidence["executable_sha256"]:
            raise RuntimeError("Packaged executable hash mismatch")
        evidence["artifact_sha256"]={"desktop":artifact_digest}
        from tools.personal_worlds_bundle import verify_packaged, ROOT
        count=verify_packaged(ROOT/"build"/"personal-worlds",extracted)
        print("PACKAGED_LIVING_WORLDS_PASS",count,flush=True)
        included_profile=stage/"included-profile"; included_profile.mkdir()
        evidence["included_world_selection"]=exercise_included_world(packaged_exe,included_profile,out,artifact_digest)
        profile=stage/"profile"
        profile.mkdir()
        env={**os.environ,"LOCALAPPDATA":str(profile)}
        started=time.perf_counter()
        process=subprocess.Popen([str(packaged_exe)],cwd=extracted,env=env)
        try:
            splash=observe_startup(process,out,"portable",artifact_digest)
            evidence["splash_capture"]="captured" if splash else "missed-fast-startup"
            if splash:
                evidence["screenshots"].append(splash)
            home,evidence["startup_first_observed"]=observe_dashboard_reveal(process,out,"portable",artifact_digest,started)
            evidence["window_restore"]=exercise_window_restore(home,out,"portable",artifact_digest)
            evidence["window_restore"]["memory_after_restore"]=process_memory_snapshot(process.pid)
            for viewport,w,h in (("compact",680,720),("wide",840,740)):
                position_home(home,w,h)
                time.sleep(1)
                home_shot=capture(home,out,"home",viewport,artifact_digest)
                evidence["screenshots"].append(home_shot)
                evidence["screenshots"].extend(capture_navigation(home,out,viewport,artifact_digest,home_shot))
                dialog=open_about(process,home)
                evidence["screenshots"].append(capture(dialog,out,"about",viewport,artifact_digest))
                if viewport=="compact":
                    # Exercise the packaged local viewer using its real About
                    # accelerator, and independently verify the extracted bytes.
                    from shiftme.legal import catalog,document_text
                    docs,notice_status=catalog(extracted)
                    if len(docs)<=2:
                        raise RuntimeError("Portable candidate lacks collected third-party notices: "+notice_status)
                    for doc in docs:
                        document_text(doc)
                    activate(dialog)
                    keyboard=user.keybd_event
                    keyboard.argtypes=(wintypes.BYTE,wintypes.BYTE,wintypes.DWORD,ctypes.c_size_t)
                    keyboard.restype=None
                    keyboard(0x11,0,0,0); keyboard(0x4C,0,0,0)
                    keyboard(0x4C,0,2,0); keyboard(0x11,0,2,0)
                    legal=wait_window(process,"Licencias y avisos de ShiftMe",10)
                    evidence["legal_viewer"]={"capture":capture(legal,out,"licenses","local",artifact_digest),
                                              "verified_documents":len(docs),"local_only":True}
                    user.PostMessageW(legal,0x0010,0,0)
                    end=time.monotonic()+5
                    while find_window(process.pid,"Licencias y avisos de ShiftMe") and time.monotonic()<end:
                        time.sleep(.1)
                    if find_window(process.pid,"Licencias y avisos de ShiftMe"):
                        raise RuntimeError("Legal viewer did not close")
                user.PostMessageW(dialog,0x0010,0,0)
                end=time.monotonic()+5
                while find_window(process.pid,"Acerca de ShiftMe") and time.monotonic()<end:
                    time.sleep(.1)
                if find_window(process.pid,"Acerca de ShiftMe"):
                    raise RuntimeError("About did not close")
            # Actual update panel opened from the foreground, without network consent.
            activate(home)
            keyboard=user.keybd_event
            keyboard.argtypes=(wintypes.BYTE,wintypes.BYTE,wintypes.DWORD,ctypes.c_size_t)
            keyboard.restype=None
            keyboard(0x11,0,0,0); keyboard(0x55,0,0,0)
            keyboard(0x55,0,2,0); keyboard(0x11,0,2,0)
            update=wait_window(process,"Actualizaciones de ShiftMe",10)
            if not user.SetWindowPos(update,None,20,20,470,355,0x0040):
                raise RuntimeError("Cannot place update panel")
            time.sleep(.3)
            evidence["update_panel"]=capture(update,out,"updates","initial",artifact_digest)
            if not user.PostMessageW(update,0x0010,0,0):
                raise RuntimeError("Cannot close update panel")
            end=time.monotonic()+5
            while find_window(process.pid,"Actualizaciones de ShiftMe") and time.monotonic()<end:
                time.sleep(.1)
            if find_window(process.pid,"Actualizaciones de ShiftMe") or (profile/"ShiftMe"/"updates-consent.json").exists():
                raise RuntimeError("Update panel close or default no-consent invariant failed")
            # Source default is paused. Verify normal app wrote only disposable cache.
            if (profile/"ShiftMe"/"settings.json").exists():
                raise RuntimeError("Startup unexpectedly wrote settings")
            user.PostMessageW(home,0x0010,0,0)
            if process.wait(timeout=15)!=0:
                raise RuntimeError("Packaged application did not exit cleanly")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
        evidence["profile_continuity"]=exercise_profile(extracted,exe.name,profile,wait_window,lambda hwnd:user.PostMessageW(hwnd,0x0010,0,0))
        evidence["gallery_editor"]=exercise_gallery(packaged_exe,profile,out,artifact_digest)
        evidence["derived_repair"]=exercise_derived_repair(packaged_exe,profile,out,artifact_digest)
        evidence["missing_primary_recovery"]=exercise_missing_primary(packaged_exe,stage/"missing-primary",out,artifact_digest)
        evidence["startup_lifecycle"]=exercise_startup(packaged_exe,profile,wait_window,find_window,
            lambda pid:find_window(pid,"ShiftMe tray",visible=False),user.PostMessageW)
    (out/"packaged-launch.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    visual={"schema":"michelslab-rendered-ui-v1","source_commit":source,
            "artifact_sha256":evidence["artifact_sha256"],"screenshots":evidence["screenshots"]}
    (out/"visual-evidence.json").write_text(json.dumps(visual,indent=2)+"\n",encoding="utf-8")
    print("PACKAGED_LAUNCH_CAPTURE_PASS",len(evidence["screenshots"]),evidence["executable_sha256"])
    print("PACKAGED_ARTIFACT_SHA256",artifact_digest)
    print("PACKAGED_LEGAL_VIEWER_PASS",evidence["legal_viewer"]["verified_documents"])
    print("PACKAGED_PROFILE_CONTINUITY_PASS",len(evidence["profile_continuity"]))
    print("PACKAGED_GALLERY_EDITOR_CANCEL_PASS",len(evidence["gallery_editor"]))
    print("PACKAGED_DERIVED_REPAIR_PASS",evidence["derived_repair"]["id_preserved"])
    print("PACKAGED_MISSING_PRIMARY_RECOVERY_PASS",evidence["missing_primary_recovery"]["consent_required"])
    print("PACKAGED_STARTUP_LIFECYCLE_PASS",",".join(evidence["startup_lifecycle"]))

if __name__=="__main__":
    main()
