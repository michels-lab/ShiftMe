"""Actual WebView2 window restore, isolated profile, no production writes."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import math
import statistics
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from PIL import Image,ImageChops,ImageStat
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings
from shiftme.library import create_theme
from tools.windows_package_smoke import user,wait_window,activate,position_home,rect,screen_frame,process_memory_snapshot

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def permanent(root):
    return {str(p.relative_to(root)):sha(p) for p in root.rglob("*")
            if p.is_file() and (p.name=="settings.json" or p.suffix==".original")}

def compare(reference,frame):
    if reference.size!=frame.size:return 255.,True
    w,h=reference.size
    scores=[]; erased=False
    for y in range(round(h*.08),round(h*.88),max(1,h//10)):
        for x in range(round(w*.03),round(w*.94),max(1,w//10)):
            tile=(x,y,min(w-3,x+w//10),min(h-3,y+h//10))
            a,b=reference.crop(tile),frame.crop(tile)
            scores.append(max(ImageStat.Stat(ImageChops.difference(a,b)).mean))
            # A near-black rectangle where the expected browser surface has
            # dark-but-nonblack chrome or imagery is independent of theme.
            mx=ImageChops.lighter(b.getchannel(0),ImageChops.lighter(b.getchannel(1),b.getchannel(2)))
            if mx.histogram()[0]+sum(mx.histogram()[1:6])>=.85*b.width*b.height and max(ImageStat.Stat(a).mean)>10:
                erased=True
    return max(scores),erased

def process_tree_memory(root_pid):
    """Sum observed process-private bytes; working sets may share pages."""
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    class Entry(ctypes.Structure):
        _fields_=[("dwSize",wintypes.DWORD),("cntUsage",wintypes.DWORD),
                  ("th32ProcessID",wintypes.DWORD),("th32DefaultHeapID",ctypes.c_size_t),
                  ("th32ModuleID",wintypes.DWORD),("cntThreads",wintypes.DWORD),
                  ("th32ParentProcessID",wintypes.DWORD),("pcPriClassBase",wintypes.LONG),
                  ("dwFlags",wintypes.DWORD),("szExeFile",wintypes.WCHAR*260)]
    kernel.CreateToolhelp32Snapshot.argtypes=(wintypes.DWORD,wintypes.DWORD)
    kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    kernel.Process32FirstW.argtypes=(wintypes.HANDLE,ctypes.POINTER(Entry))
    kernel.Process32FirstW.restype=wintypes.BOOL
    kernel.Process32NextW.argtypes=kernel.Process32FirstW.argtypes
    kernel.Process32NextW.restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    handle=kernel.CreateToolhelp32Snapshot(2,0)
    if handle==ctypes.c_void_p(-1).value:raise OSError("Process snapshot unavailable")
    processes={}
    try:
        entry=Entry();entry.dwSize=ctypes.sizeof(entry)
        ok=kernel.Process32FirstW(handle,ctypes.byref(entry))
        while ok:
            processes[entry.th32ProcessID]=(entry.th32ParentProcessID,entry.szExeFile)
            ok=kernel.Process32NextW(handle,ctypes.byref(entry))
    finally:kernel.CloseHandle(handle)
    owned={root_pid}
    while True:
        children={pid for pid,(parent,_) in processes.items() if parent in owned}
        if children<=owned:break
        owned.update(children)
    rows=[{"image":processes.get(pid,(0,"unknown"))[1],**process_memory_snapshot(pid)}
          for pid in sorted(owned)]
    observed=[row for row in rows if row["status"]=="observed"]
    return {"processes":len(rows),"observed":len(observed),
            "private_mib_sum":round(sum(r["private_mib"] for r in observed),2),
            "working_set_mib_sum":round(sum(r["working_set_mib"] for r in observed),2),
            "scope":"descendants at snapshot; working sets can double-count shared pages",
            "rows":rows}

def capture_stable(hwnd):
    box=rect(hwnd); before=screen_frame(box)
    deadline=time.perf_counter()+5
    while time.perf_counter()<deadline:
        time.sleep(.1)
        after=screen_frame(box)
        error,erased=compare(before,after)
        if error<=3 and not erased:return after
        before=after
    raise RuntimeError("Baseline did not settle")

def test(exe,engine,out,root,*,cycles=5):
    ident=create_theme(root,"Seis fases",{p:scene(p,640,360) for p in PHASES})
    save_settings(root,Settings(theme=ident))
    before=permanent(root)
    user.ShowWindow.argtypes=(wintypes.HWND,ctypes.c_int)
    user.IsIconic.argtypes=(wintypes.HWND,)
    user.IsIconic.restype=wintypes.BOOL
    user.SetCursorPos.argtypes=(ctypes.c_int,ctypes.c_int)
    user.GetForegroundWindow.restype=wintypes.HWND
    user.PostMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
    process=subprocess.Popen([str(exe),"--fixture",str(engine),str(root)])
    rows=[]
    try:
        hwnd=wait_window(process,"ShiftMe — WebView2 listo",60)
        position_home(hwnd,840,740)
        activate(hwnd)
        user.SetCursorPos(0,0)
        user.GetDpiForWindow.argtypes=(wintypes.HWND,)
        user.GetDpiForWindow.restype=wintypes.UINT
        user.GetWindowDpiAwarenessContext.argtypes=(wintypes.HWND,)
        user.GetWindowDpiAwarenessContext.restype=ctypes.c_void_p
        user.AreDpiAwarenessContextsEqual.argtypes=(ctypes.c_void_p,ctypes.c_void_p)
        user.AreDpiAwarenessContextsEqual.restype=wintypes.BOOL
        native_dpi=user.GetDpiForWindow(hwnd)
        per_monitor_v2=bool(user.AreDpiAwarenessContextsEqual(user.GetWindowDpiAwarenessContext(hwnd),ctypes.c_void_p(-4)))
        if not native_dpi or not per_monitor_v2:raise RuntimeError("Host is not per-monitor DPI aware v2")
        reference=capture_stable(hwnd)
        w,h=reference.size
        if max(ImageStat.Stat(reference.crop((round(w*.3),round(h*.4),round(w*.7),round(h*.65)))).stddev)<6:
            raise RuntimeError("Missing real preview pixels")
        baseline=out/"webview2-home.png"
        reference.save(baseline)
        box=rect(hwnd)
        memory_before=process_tree_memory(process.pid)
        dwell_sequence=(.2,1.,3.,.2,1.) if cycles==5 else tuple((.2,.3,1.,.2,.5,.2,1.,.3,.2,3.)[i%10] for i in range(cycles))
        for cycle,dwell in enumerate(dwell_sequence,1):
            user.ShowWindow(hwnd,6)
            if not user.IsIconic(hwnd):raise RuntimeError("Minimize failed")
            time.sleep(dwell)
            began=time.perf_counter()
            user.ShowWindow(hwnd,9)
            first=None; complete=None; black=0; count=0
            first_bad=None
            while time.perf_counter()-began<5:
                if user.GetForegroundWindow()!=hwnd or user.IsIconic(hwnd) or rect(hwnd)!=box:
                    time.sleep(.02);continue
                image=screen_frame(box)
                ms=round((time.perf_counter()-began)*1000,2)
                if user.GetForegroundWindow()!=hwnd or rect(hwnd)!=box:continue
                if first is None:first=ms
                count+=1
                error,erased=compare(reference,image)
                if erased:black+=1
                if error<=5 and not erased:
                    complete=ms
                    path=out/f"webview2-restore-{cycle}.png"
                    image.save(path);break
                if first_bad is None:
                    path=out/f"webview2-incomplete-{cycle}.png";image.save(path)
                    first_bad={"path":path.name,"sha256":sha(path),"error":round(error,3)}
                time.sleep(.02)
            row={"cycle":cycle,"dwell_ms":round(dwell*1000),"first_capture_ms":first,
                 "first_complete_ms":complete,"erased_frames":black,"observed_frames":count,
                 "paint_gap_ms":round(complete-first,2) if complete is not None else None,
                 "first_incomplete":first_bad}
            rows.append(row)
            print("WEBVIEW2_RESTORE",json.dumps(row),flush=True)
        memory_after=process_tree_memory(process.pid)
        latency=sorted(row['first_complete_ms'] for row in rows if row['first_complete_ms'] is not None)
        latency_stats={"count":len(latency),"median_ms":round(statistics.median(latency),2) if latency else None,
                       "p95_ms":latency[math.ceil(.95*len(latency))-1] if latency else None,
                       "max_ms":max(latency) if latency else None,
                       "erased_frames":sum(row['erased_frames'] for row in rows)}
        if not user.PostMessageW(hwnd,0x0010,0,0) or process.wait(timeout=75)!=0:
            raise RuntimeError("Could not close candidate")
        metrics=json.loads((root/"webview-fixture-metrics.json").read_text())
        display=json.loads((root/"webview-fixture-display.json").read_text())
        g=display["geometry"]
        if (display["splashPaints"]<1 or display["splashDismissals"]!=1 or display["dpi"]!=native_dpi or
            display["zoom"]!=1 or abs(g["dpr"]-native_dpi/96)>0.02 or
            abs(g["width"]*g["dpr"]-display["width"])>6 or abs(g["height"]*g["dpr"]-display["height"])>6):
            raise RuntimeError("Native splash or device-pixel geometry mismatch")
        display.update({"per_monitor_v2":per_monitor_v2,"native_dpi":native_dpi,"scope":"actual hosted monitor DPI; no synthetic or physical multi-monitor claim"})
        (out/"webview2-display.json").write_text(json.dumps(display,indent=2),encoding="utf-8")
        print("WEBVIEW2_NATIVE_DISPLAY_PASS",json.dumps(display),flush=True)
        unchanged=before==permanent(root)
        report={"source":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
                "host_sha256":sha(exe),"engine_sha256":sha(engine),"baseline_sha256":sha(baseline),"cycles":rows,
                "bridge":metrics,"profile_unchanged":unchanged,"latency":latency_stats,
                "memory_before_restore":memory_before,"memory_after_restore":memory_after,
                "scope":"internal WebView2 migration host; actual foreground Windows frames; not installer or physical acceptance"}
        (out/"webview2-restore.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        if metrics!={"ready":True,"stateRequests":1,"previewRequests":1,"navigations":1,"saveRequests":0,"auditionRequests":0}:
            raise RuntimeError("Dashboard reloaded or rendered again during restore")
        if not unchanged:raise RuntimeError("Profile bytes changed")
        if any(row["first_complete_ms"] is None or row["erased_frames"] or row["paint_gap_ms"]>500 for row in rows):
            raise RuntimeError("WebView2 restore quality gate failed")
        if cycles>=50 and (len(latency)!=cycles or latency_stats["max_ms"]>500):
            raise RuntimeError(f"{cycles}-cycle total restore latency target failed")
        print("WEBVIEW2_LATENCY",json.dumps(latency_stats),flush=True)
        print("WEBVIEW2_MEMORY",json.dumps({"before":memory_before,"after":memory_after}),flush=True)
        print("WEBVIEW2_RESTORE_GATE_PASS",json.dumps(metrics),flush=True)
    finally:
        if process.poll() is None:
            process.kill();process.wait(timeout=10)

def test_mutations(exe,engine,out,root):
    """Drive actual frontend handlers and verify disk, backup and OS state."""
    from shiftme.core import load_settings
    from shiftme.library import activation_bitmap
    from shiftme.snapshots import inventory
    from shiftme.windows import get_wallpaper,set_wallpaper,wallpaper_matches
    ident=create_theme(root,"Seis fases",{p:scene(p,640,360) for p in PHASES})
    save_settings(root,Settings(theme=ident))
    originals={k:v for k,v in permanent(root).items() if k.endswith(".original")}
    previous=get_wallpaper()
    user.PostMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
    process=subprocess.Popen([str(exe),"--fixture-mutations",str(engine),str(root)])
    try:
        hwnd=wait_window(process,"ShiftMe — WebView2 acciones verificadas",100)
        expected=root/"expected-night.bmp"
        expected.write_bytes(activation_bitmap(root,ident,"night"))
        if not wallpaper_matches(expected,get_wallpaper()):
            raise RuntimeError("Windows did not retain the verified night wallpaper")
        settings=load_settings(root)
        expected_times=("00:00","05:00","09:00","12:00","17:00","20:00")
        print("WEBVIEW2_SAVED_PROFILE",json.dumps({"theme_matches":settings.theme==ident,"times":settings.schedule.times,"automatic":settings.automatic}),flush=True)
        if settings.theme!=ident or settings.schedule.times!=expected_times or settings.automatic:
            raise RuntimeError("Unexpected saved profile")
        valid,damaged=inventory(root,decode=True)
        if len(valid)!=2 or damaged or any(g.settings!=settings for g in valid):
            raise RuntimeError("Verified automatic backup not retained")
        if {k:v for k,v in permanent(root).items() if k.endswith(".original")}!=originals:
            raise RuntimeError("Original image bytes changed")
        activate(hwnd)
        image=capture_stable(hwnd)
        image.save(out/"webview2-applied.png")
        if not user.PostMessageW(hwnd,0x0010,0,0) or process.wait(timeout=75)!=0:
            raise RuntimeError("Could not close mutation host")
        metrics=json.loads((root/"webview-fixture-metrics.json").read_text())
        if not metrics["ready"] or metrics["saveRequests"]!=1 or metrics["auditionRequests"]!=1 or metrics["navigations"]!=1:
            raise RuntimeError("Unexpected UI transaction count")
        report={"settings":settings.encode(),"backups":len(valid),"originals_unchanged":True,
                "actual_wallpaper_confirmed":True,"bridge":metrics}
        (out/"webview2-actions.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        print("WEBVIEW2_ACTIONS_PASS",json.dumps(report),flush=True)
    finally:
        if process.poll() is None:
            process.kill();process.wait(timeout=10)
        # Dedicated disposable Windows runner only; return its desktop to the
        # selection captured before the explicit fixture audition.
        set_wallpaper(previous)

def test_scheduler(exe,engine,out,root):
    """Resume through the real UI, wait for verified automatic native write,
    pause through the UI, then independently verify wallpaper and backups."""
    from datetime import datetime
    from shiftme.core import Schedule,load_settings
    from shiftme.library import activation_bitmap
    from shiftme.snapshots import inventory
    from shiftme.windows import get_wallpaper,set_wallpaper,wallpaper_matches
    ident=create_theme(root,"Horario fixture",{p:scene(p,640,360) for p in PHASES})
    now=datetime.now()
    points=sorted((now.hour*60+now.minute+120+i*240)%1440 for i in range(6))
    schedule=Schedule(tuple(f"{v//60:02}:{v%60:02}" for v in points))
    save_settings(root,Settings(schedule=schedule,theme=ident))
    originals={k:v for k,v in permanent(root).items() if k.endswith(".original")}
    previous=get_wallpaper()
    user.PostMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
    process=subprocess.Popen([str(exe),"--fixture-scheduler",str(engine),str(root)])
    try:
        hwnd=wait_window(process,"ShiftMe — WebView2 programación verificada",100)
        settings=load_settings(root)
        if settings.automatic or settings.theme!=ident or settings.schedule!=schedule:
            raise RuntimeError("Scheduler stop was not durably confirmed")
        valid,damaged=inventory(root,decode=True)
        if len(valid)!=2 or damaged or valid[0].settings!=settings or not valid[1].settings.automatic:
            raise RuntimeError("Scheduler profile generations did not preserve both transitions")
        if {k:v for k,v in permanent(root).items() if k.endswith(".original")}!=originals:
            raise RuntimeError("Original image bytes changed")
        activate(hwnd)
        capture_stable(hwnd).save(out/"webview2-scheduler-paused.png")
        if not user.PostMessageW(hwnd,0x0010,0,0) or process.wait(timeout=75)!=0:
            raise RuntimeError("Could not drain scheduler host")
        metrics=json.loads((root/"webview-fixture-metrics.json").read_text())
        if (metrics.get("trayHidden")!=1 or metrics.get("trayRestored")!=1 or
                metrics.get("trayPauseRequests")!=1 or metrics.get("trayPauseConfirmed") is not True):
            raise RuntimeError("Native tray hide/pause/restore did not complete")
        phase=metrics.get("scheduledPhase")
        if not metrics["ready"] or metrics["resumeRequests"]!=1 or metrics["pauseRequests"]!=1 or metrics["auditionRequests"]!=0 or phase not in PHASES:
            raise RuntimeError("Expected one automatic application, not a manual audition")
        if metrics.get("nativeBatches",0)<1 or metrics.get("scheduledApplications",0)<2:
            raise RuntimeError("Native notification did not trigger an independently confirmed reapplication")
        expected=root/"expected-scheduled.bmp"
        expected.write_bytes(activation_bitmap(root,ident,phase))
        if not wallpaper_matches(expected,get_wallpaper()):
            raise RuntimeError("Windows did not retain the verified scheduled wallpaper")
        about=[]
        for width in (824,680):
            source=root/f"webview-fixture-about-{width}.png"
            with Image.open(source) as image:
                image.verify()
            dest=out/f"webview2-about-{width}.png"
            dest.write_bytes(source.read_bytes())
            about.append({"width":width,"sha256":sha(dest)})
        report={"settings":settings.encode(),"backups":len(valid),"originals_unchanged":True,
                "actual_scheduled_wallpaper_confirmed":True,"about":about,"bridge":metrics,
                "native_event_scope":"synthetic WinForms power/unlock/display messages; physical events not exercised"}
        (out/"webview2-scheduler.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        print("WEBVIEW2_SCHEDULER_PASS",json.dumps(report),flush=True)
    finally:
        if process.poll() is None:
            process.kill();process.wait(timeout=10)
        set_wallpaper(previous)

def test_production_entry(exe,engine,out,root):
    """Real production arguments in a disposable per-user directory, no Setup."""
    from tools.stage_webview_bundle import verify
    from shiftme.locking import exclusive,BusyError
    from tools.windows_package_smoke import find_window
    local=root/"LocalAppData"
    profile=local/"ShiftMe"
    ident=create_theme(profile,"Perfil de producción",{p:scene(p,640,360) for p in PHASES})
    save_settings(profile,Settings(theme=ident))
    before=permanent(profile)
    adjacent=exe.parent/"engine"
    if exe.name!="ShiftMe.exe" or engine!=adjacent/"ShiftMeEngine.exe":
        raise RuntimeError("Production test must use the staged normal entrypoint")
    bundle=verify(exe.parent)
    env=dict(os.environ,LOCALAPPDATA=str(local))
    process=subprocess.Popen([str(exe),"--background"],env=env)
    children=[]
    title="ShiftMe — WebView2 listo"
    try:
        deadline=time.monotonic()+75
        while time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError("Production host exited")
            hwnd=find_window(process.pid,title,visible=False)
            if hwnd and not user.IsWindowVisible(hwnd):break
            time.sleep(.1)
        else:raise RuntimeError("Background host did not enter the native tray")
        try:
            with exclusive(profile/"app.lock"):pass
        except BusyError:pass
        else:raise RuntimeError("Production host did not own the shared profile lease")
        duplicate=subprocess.Popen([str(exe),"--background"],env=env);children.append(duplicate)
        if duplicate.wait(timeout=30)!=0 or user.IsWindowVisible(hwnd):
            raise RuntimeError("Duplicate login did not exit quietly")
        duplicate=subprocess.Popen([str(exe)],env=env);children.append(duplicate)
        if duplicate.wait(timeout=30)!=0:raise RuntimeError("Foreground duplicate failed to signal owner")
        restored=wait_window(process,title,30)
        if restored!=hwnd:raise RuntimeError("Activation did not restore the original HWND")
        activate(hwnd)
        capture_stable(hwnd).save(out/"webview2-production-entry.png")
        user.PostMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
        if not user.PostMessageW(hwnd,0x0010,0,0) or process.wait(timeout=75)!=0:
            raise RuntimeError("Production host did not drain")
        with exclusive(profile/"app.lock"):pass
        if before!=permanent(profile) or (profile/"webview-fixture-metrics.json").exists():
            raise RuntimeError("Production launch mutated paused profile or emitted fixture metrics")
        # An invalid profile must fail before granting owner admission.
        settings=profile/"settings.json"
        saved_bytes=settings.read_bytes()
        settings.write_bytes(b"invalid")
        failed=subprocess.run([str(adjacent/"ShiftMeEngine.exe"),"--production"],env=env,
                              input=b"",capture_output=True,timeout=30)
        messages=[json.loads(line) for line in failed.stdout.splitlines()]
        if (failed.returncode==0 or not messages or messages[-1]["admission"]!="error" or
                any(m["admission"]=="owner" for m in messages) or settings.read_bytes()!=b"invalid"):
            raise RuntimeError("Invalid profile was not rejected intact")
        with exclusive(profile/"app.lock"):pass
        # Actual packaged engine, explicit recovery wire protocol. The native
        # confirmation dialog itself still needs interactive UI acceptance.
        from shiftme.snapshots import create_generation
        from shiftme.native_recovery import NativeRecovery
        from shiftme.core import load_settings
        settings.write_bytes(saved_bytes)
        create_generation(profile)
        settings.unlink()
        originals_before={k:v for k,v in permanent(profile).items() if k.endswith(".original")}
        cancelled=subprocess.run([str(adjacent/"ShiftMeEngine.exe"),"--production"],env=env,
                                 input=b'{"op":"cancel"}\n',capture_output=True,timeout=45)
        messages=[json.loads(line) for line in cancelled.stdout.splitlines()]
        if cancelled.returncode or [m["admission"] for m in messages]!=["reviewing","recovery","cancelled"] or settings.exists():
            raise RuntimeError("Recovery cancellation changed the profile")
        choice=next(row["id"] for row in NativeRecovery(profile).inspect() if row["kind"]=="library")
        request=json.dumps({"op":"recover","id":choice}).encode()+b"\n"
        recovered=subprocess.run([str(adjacent/"ShiftMeEngine.exe"),"--production"],env=env,
                                 input=request,capture_output=True,timeout=60)
        messages=[json.loads(line) for line in recovered.stdout.splitlines()]
        if recovered.returncode or [m["admission"] for m in messages]!=["reviewing","recovery","owner"]:
            raise RuntimeError("Explicit packaged recovery failed")
        after=permanent(profile)
        if load_settings(profile).automatic or any(after.get(k)!=v for k,v in originals_before.items()):
            raise RuntimeError("Recovery activated automation or lost originals")
        with exclusive(profile/"app.lock"):pass
        # Exercise real packaged catalog using a separate disposable profile.
        from shiftme.personal_worlds import receipt
        from shiftme.library import originals
        from hashlib import sha256
        rows=receipt(Path.cwd()/"build"/"personal-worlds")
        world=rows[0]
        worlds_local=root/"worlds-LocalAppData"
        worlds_profile=worlds_local/"ShiftMe"
        worlds_profile.mkdir(parents=True)
        initial=Settings()
        save_settings(worlds_profile,initial)
        commands=[{"id":1,"op":"state"},{"id":2,"op":"included_review","file":world["file"]},
                  {"id":3,"op":"collection_commit","indices":[0]},{"id":4,"op":"state"}]
        result=subprocess.run([str(engine),"--production"],env=dict(env,LOCALAPPDATA=str(worlds_local)),
            input=b"".join(json.dumps(x).encode()+b"\n" for x in commands),capture_output=True,timeout=180)
        messages=[json.loads(line) for line in result.stdout.splitlines()]
        if result.returncode or len(messages)!=5 or messages[0].get("admission")!="owner" or not all(x.get("ok") for x in messages[1:]):
            raise RuntimeError("Packaged included world review failed")
        catalog=messages[1]["data"]["included"]
        if catalog["worlds"]!=[{"file":r["file"],"name":r["name"]} for r in rows] or catalog["status"]!="personal_preview_not_official":
            raise RuntimeError("Packaged included catalog mismatch")
        added=messages[3]["data"]["collections"][0]
        name,images=originals(worlds_profile,added["id"])
        if not added["added"] or name!=world["name"] or {p:sha256(v).hexdigest() for p,v in images.items()}!=world["phases"] or load_settings(worlds_profile)!=initial:
            raise RuntimeError("Packaged world originals or inactive profile not preserved")
        print("NATIVE_INCLUDED_WORLD_IMPORT_PASS",len(rows),flush=True)
        if bundle!=verify(exe.parent):raise RuntimeError("Production launch changed bundle contents")
        report={"source":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
                "host_sha256":sha(exe),"engine_sha256":sha(adjacent/"ShiftMeEngine.exe"),
                "bundle_manifest_sha256":sha(exe.parent/"webview-bundle.json"),
                "background_hidden":True,"duplicate_background_quiet":True,
                "foreground_restored_same_hwnd":True,"lease_released":True,
                "paused_profile_unchanged":True,"invalid_profile_preserved":True,
                "recovery_cancelled_intact":True,"explicit_packaged_recovery_paused":True,
                "included_worlds":len(rows),"included_originals_verified":True,
                "scope":"production entrypoint in isolated hosted LocalAppData; not installed Setup or physical login"}
        (out/"webview2-production-entry.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        print("WEBVIEW2_PRODUCTION_ENTRY_PASS",json.dumps(report),flush=True)
    finally:
        for child in children+[process]:
            if child.poll() is None:
                subprocess.run(["taskkill","/PID",str(child.pid),"/T","/F"],capture_output=True)
                child.wait(timeout=10)

def main():
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise SystemExit("Dedicated hosted Windows desktop required")
    parser=argparse.ArgumentParser()
    parser.add_argument("--exe",required=True,type=Path)
    parser.add_argument("--engine",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--mutations",action="store_true")
    mode.add_argument("--scheduler",action="store_true")
    mode.add_argument("--production-entry",action="store_true")
    mode.add_argument("--stress",action="store_true")
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="shiftme-webview-fixture-") as tmp:
        operation=test_production_entry if args.production_entry else (test_scheduler if args.scheduler else (test_mutations if args.mutations else test))
        if args.stress:
            test(args.exe.resolve(),args.engine.resolve(),args.out.resolve(),Path(tmp),cycles=100)
        else:
            operation(args.exe.resolve(),args.engine.resolve(),args.out.resolve(),Path(tmp))

if __name__=="__main__":main()

