"""Hosted clean install/reinstall/uninstall of the exact native internal Setup."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from ctypes import wintypes
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import create_theme
from shiftme.startup import Startup,command_for,registry_backend
from tools.build_windows_setup import sha
from tools.installed_inventory import verify_installed
from tools.native_notice_bundle import verify_packaged,read_json
from tools.stage_webview_bundle import MANIFEST
from tools.windows_package_smoke import user,wait_window,activate,position_home,rect,screen_frame
from tools.windows_webview_restore import capture_stable,compare,permanent

def run(cmd,env,timeout=240):
    subprocess.run([str(x) for x in cmd],env=env,timeout=timeout,check=True)

def launch(exe,env,out,label):
    process=subprocess.Popen([str(exe)],env=env,cwd=exe.parent)
    try:
        hwnd=wait_window(process,"ShiftMe — WebView2 listo",75)
        position_home(hwnd,840,740)
        activate(hwnd)
        user.SetCursorPos(0,0)
        reference=capture_stable(hwnd)
        reference.save(out/(label+"-home.png"))
        user.ShowWindow.argtypes=(wintypes.HWND,ctypes.c_int)
        user.IsIconic.argtypes=(wintypes.HWND,)
        user.IsIconic.restype=wintypes.BOOL
        user.GetForegroundWindow.restype=wintypes.HWND
        box=rect(hwnd)
        cycles=[]
        for cycle in range(1,6):
            user.ShowWindow(hwnd,6)
            if not user.IsIconic(hwnd):raise RuntimeError("Installed minimize failed")
            time.sleep(.3)
            start=time.perf_counter()
            user.ShowWindow(hwnd,9)
            first=None
            complete=None
            erased=0
            while time.perf_counter()-start<5:
                if user.GetForegroundWindow()!=hwnd or user.IsIconic(hwnd) or rect(hwnd)!=box:
                    time.sleep(.02);continue
                frame=screen_frame(box)
                ms=round((time.perf_counter()-start)*1000,2)
                if user.GetForegroundWindow()!=hwnd or rect(hwnd)!=box:continue
                if first is None:first=ms
                error,black=compare(reference,frame)
                erased+=int(black)
                if error<=5 and not black:
                    complete=ms
                    frame.save(out/f"{label}-restore-{cycle}.png")
                    break
                time.sleep(.02)
            cycles.append({"cycle":cycle,"first_ms":first,"complete_ms":complete,"erased_frames":erased})
            if complete is None or complete>500 or erased:raise RuntimeError("Installed restore gate failed")
        user.PostMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
        if not user.PostMessageW(hwnd,0x0010,0,0) or process.wait(timeout=75)!=0:
            raise RuntimeError("Installed native host did not close")
        return cycles
    finally:
        if process.poll() is None:
            subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True)
            process.wait(timeout=15)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--setup",type=Path,required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise SystemExit("Hosted Windows runner only")
    setup=args.setup.resolve(strict=True)
    build=json.loads(args.manifest.read_text(encoding="utf-8"))
    source=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    if (build["schema"]!="shiftme-native-internal-setup-v1" or build["source_commit"]!=source or
            build["setup_sha256"]!=sha(setup)):
        raise ValueError("Exact native Setup receipt required")
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    evidence={"source_commit":source,"setup_sha256":sha(setup),"checks":{},
              "scope":"internal actual Setup clean/reinstall/uninstall; no historical upgrade or redistribution claim"}
    with tempfile.TemporaryDirectory(prefix="shiftme-native-installed-") as tmp:
        stage=Path(tmp)
        local=stage/"LocalAppData"
        root=local/"ShiftMe"
        install=stage/"Installed ShiftMe"
        ident=create_theme(root,"Installed continuity",{p:scene(p,640,360) for p in PHASES})
        expected=Settings(theme=ident,display_mode="fill")
        save_settings(root,expected)
        before=permanent(root)
        env={**os.environ,"LOCALAPPDATA":str(local)}
        exe=install/"ShiftMe.exe"
        startup=None
        def preserved():
            if permanent(root)!=before or load_settings(root)!=expected:
                raise RuntimeError("Permanent profile changed")
        def install_run(label,lang):
            run([setup,"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/TASKS=",
                 f"/DIR={install}",f"/LANG={lang}",f"/LOG={out/(label+'.log')}"],env)
            evidence["checks"][label]=verify_installed(install,build["bundle"],build["installed_static"])
            distribution=verify_packaged(install,read_json(install/MANIFEST))
            if distribution!=build["distribution_integrity"]:raise RuntimeError("Installed notices differ")
            evidence.setdefault("distribution_integrity",{})[label]=distribution
            preserved()
        try:
            install_run("install","spanish")
            evidence["checks"]["first_launch"]=launch(exe,env,out,"installed")
            preserved()
            startup=Startup(command_for(exe),*registry_backend())
            if startup.state()!="off":raise RuntimeError("Refusing to change an existing startup entry")
            startup.set_enabled(True)
            install_run("reinstall","english")
            if startup.state()!="on":raise RuntimeError("Reinstall changed startup consent")
            evidence["checks"]["reinstalled_launch"]=launch(exe,env,out,"reinstalled")
            preserved()
            run([install/"unins000.exe","/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART",f"/LOG={out/'uninstall.log'}"],env)
            deadline=time.monotonic()+30
            while exe.exists() and time.monotonic()<deadline:time.sleep(.2)
            if exe.exists() or startup.state()!="off":
                raise RuntimeError("Native uninstall failed or owned startup remained")
            preserved()
            evidence["checks"]["uninstall"]=True
            evidence["checks"]["originals_settings_preserved"]=True
        finally:
            if startup is not None and startup.state()=="on":startup.set_enabled(False)
            (out/"native-installed-lifecycle.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print("NATIVE_INTERNAL_INSTALLED_PASS",evidence["setup_sha256"],flush=True)

if __name__=="__main__":main()
