"""Real v0.2.5 Tk Setup to native Setup compatibility gate, hosted only.

The baseline is rebuilt from the exact stable source tag, not claimed to be
the published binary. No wildcard removal of previous payloads is allowed.
Unexpected old or foreign files are recorded and block upgrade acceptance.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from shiftme.art import scene
from shiftme.core import PHASES,Settings,Schedule,save_settings,load_settings
from shiftme.library import create_theme
from shiftme.startup import Startup,command_for,registry_backend
from tools.build_windows_setup import sha
from tools.installed_inventory import scan,manifest_map,verify_installed,INNO
from tools.windows_native_installed_smoke import launch,run
from tools.windows_webview_restore import permanent

BASELINE="33a2ee9a042b1e13b772e30258ec7aac182448da"

def checked(directory,receipt,schema,source):
    path=directory/"ShiftMe-Setup.exe"
    data=json.loads((directory/receipt).read_text(encoding="utf-8"))
    if data["schema"]!=schema or data["source_commit"]!=source or data["setup_sha256"]!=sha(path):
        raise ValueError("Setup source or hash mismatch")
    return path,data

def classify_leftovers(install,old,new):
    actual=manifest_map(scan(install))
    old_rows=manifest_map(old["bundle"]+old["installed_static"])
    expected=manifest_map(new["bundle"]+new["installed_static"])
    allowed={p.casefold() for p in INNO}
    rows=[]
    for key,row in sorted(actual.items()):
        if key in expected or key in allowed:continue
        category="verified-obsolete" if old_rows.get(key)==row else "unowned-or-changed"
        rows.append({**row,"category":category})
    return rows

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path,required=True)
    parser.add_argument("--candidate",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise SystemExit("Hosted Windows runner only")
    source=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    baseline=args.baseline.resolve(strict=True)
    if subprocess.check_output(["git","rev-parse","HEAD"],cwd=baseline,text=True).strip()!=BASELINE:
        raise ValueError("Wrong stable source checkout")
    old,old_meta=checked(baseline/"dist/setup","setup-build.json","shiftme-setup-build-v1",BASELINE)
    new,new_meta=checked(args.candidate.resolve(strict=True),"native-setup-build.json","shiftme-native-internal-setup-v1",source)
    if old_meta["version"]!="0.2.5" or tuple(map(int,new_meta["version"].split(".")))<=(0,2,5):
        raise ValueError("Expected newer native version")
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    evidence={"scope":"stable v0.2.5 source rebuild; not published asset",
              "baseline":BASELINE,"candidate":source,"old_setup_sha256":sha(old),"new_setup_sha256":sha(new),"checks":{}}
    with tempfile.TemporaryDirectory(prefix="shiftme-native-upgrade-") as tmp:
        stage=Path(tmp);local=stage/"LocalAppData";root=local/"ShiftMe"
        install=stage/"Installed ShiftMe";exe=install/"ShiftMe.exe"
        env={**os.environ,"LOCALAPPDATA":str(local)}
        expected=None;startup=None
        def setup_run(path,label):
            run([path,"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/TASKS=",f"/DIR={install}",f"/LOG={out/(label+'.log')}"],env)
        try:
            setup_run(old,"stable-install")
            evidence["checks"]["baseline_tree"]=verify_installed(install,old_meta["bundle"],old_meta["installed_static"])
            # Seed the real baseline using its own modules and canonical profile.
            code='from shiftme.core import PHASES,Settings,Schedule,data_root,save_settings; from shiftme.art import scene; from shiftme.library import create_theme; r=data_root(); i=create_theme(r,"Stable continuity",{p:scene(p,640,360) for p in PHASES}); save_settings(r,Settings(schedule=Schedule(("00:00","05:15","09:10","12:00","17:30","21:20")),theme=i,automatic=False,display_mode="fill"))'
            subprocess.run([os.sys.executable,"-c",code],cwd=baseline,env=env,check=True,timeout=60)
            expected=load_settings(root);before=permanent(root)
            startup=Startup(command_for(exe),*registry_backend())
            if startup.state()!="off":raise RuntimeError("Existing startup entry")
            startup.set_enabled(True)
            setup_run(new,"native-upgrade")
            if startup.state()!="on" or permanent(root)!=before or load_settings(root)!=expected:
                raise RuntimeError("Upgrade changed startup consent or permanent profile")
            evidence["checks"]["profile_startup_preserved"]=True
            leftovers=classify_leftovers(install,old_meta,new_meta)
            evidence["leftovers"]=leftovers
            print("NATIVE_UPGRADE_LEFTOVERS",len(leftovers),flush=True)
            # Record even if obsolete files block admission; never silently
            # delete unknown or locally modified files to force a green gate.
            evidence["checks"]["native_launch"]=launch(exe,env,out,"upgraded")
            if permanent(root)!=before:raise RuntimeError("Upgrade launch changed profile")
            evidence["checks"]["exact_tree"]=verify_installed(install,new_meta["bundle"],new_meta["installed_static"])
            run([install/"unins000.exe","/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART"],env)
            deadline=time.monotonic()+30
            while exe.exists() and time.monotonic()<deadline:time.sleep(.2)
            if exe.exists() or startup.state()!="off" or permanent(root)!=before:
                raise RuntimeError("Upgrade uninstall changed profile or startup")
            evidence["checks"]["uninstall_preserved"]=True
        finally:
            if startup is not None and startup.state()=="on":startup.set_enabled(False)
            (out/"native-upgrade.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print("NATIVE_HISTORICAL_UPGRADE_PASS",flush=True)

if __name__=="__main__":main()
