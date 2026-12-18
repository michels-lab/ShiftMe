"""Install historical 0.1.0 Setup, upgrade in place to exact candidate.
Only disposable hosted Windows; no historical or candidate binary is published.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from shiftme.core import LEGACY_PHASES,load_settings
from shiftme.library import originals,require_complete
from shiftme.startup import Startup,command_for,registry_backend
from shiftme.windows import get_wallpaper
from tools.build_windows_setup import sha
from tools.windows_installed_smoke import installed_files,launch,run
from tools.installed_inventory import row, LEGACY_GUIDE
from tools.windows_profile_continuity import fingerprint

BASELINE="b739a7da360c7c2ccc86335c652600128d09f161"

def checked(path,expected_sha):
    data=json.loads((path/"setup-build.json").read_text(encoding="utf-8"))
    exe=path/"ShiftMe-Setup.exe"
    if data["schema"]!="shiftme-setup-build-v1" or data["source_commit"]!=expected_sha or data["setup_sha256"]!=sha(exe):
        raise ValueError("Setup source/hash mismatch")
    return exe,data

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--baseline",type=Path,required=True)
    ap.add_argument("--candidate",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    if os.name!="nt" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or os.environ.get("GITHUB_ACTIONS")!="true":
        raise SystemExit("Hosted disposable Windows only")
    out=a.out.resolve(); out.mkdir(parents=True,exist_ok=False)
    baseline=a.baseline.resolve(strict=True)
    old,old_meta=checked(baseline/"dist/setup",BASELINE)
    new,new_meta=checked(a.candidate.resolve(strict=True),os.environ["CANDIDATE_SHA"])
    if old_meta["version"]!="0.1.0" or tuple(map(int,new_meta["version"].split(".")))<=tuple(map(int,old_meta["version"].split("."))):
        raise ValueError("Expected strictly newer real app version")
    evidence={"baseline":old_meta["source_commit"],"candidate":new_meta["source_commit"],"old_version":old_meta["version"],"new_version":new_meta["version"],"old_setup_sha256":sha(old),"new_setup_sha256":sha(new),"checks":[],"screenshots":[]}
    with tempfile.TemporaryDirectory(prefix="shiftme-upgrade-") as tmp:
        stage=Path(tmp); profile=stage/"profile"; profile.mkdir()
        root=profile/"ShiftMe"; install=stage/"Installed ShiftMe"; exe=install/"ShiftMe.exe"
        env={**os.environ,"LOCALAPPDATA":str(profile)}
        startup=None
        def install_setup(setup,meta,label,**options):
            run([setup,"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/TASKS=",f"/DIR={install}",f"/LOG={out/(label+'.log')}"],env)
            checked=installed_files(install,meta["bundle"],meta.get("installed_static"),**options)
            evidence.setdefault("exact_installed_tree",{})[label]=checked
            print("EXACT_INSTALLED_TREE_PASS",label,checked,flush=True)
            evidence["checks"].append(label)
        try:
            install_setup(old,old_meta,"BASELINE_INSTALLED",historical=True)
            old_guide=install/LEGACY_GUIDE
            legacy_guide=row(old_guide,LEGACY_GUIDE) if old_guide.is_file() else None
            # Use the historical source and its own schema writer, not a candidate imitation.
            code='from shiftme.core import PHASES,Settings,Schedule,data_root,save_settings; from shiftme.art import scene; from shiftme.library import create_theme; r=data_root(); i=create_theme(r,"Legacy installed theme",{p:scene(p,32,18) for p in PHASES}); save_settings(r,Settings(Schedule(("05:15","09:10","17:30","21:20")),i,False,"fill"))'
            subprocess.run([sys.executable,"-c",code],cwd=baseline,env=env,check=True,timeout=30)
            evidence["screenshots"].append(launch(exe,env,out,"baseline",sha(old)))
            raw=json.loads((root/"settings.json").read_text())
            if raw["schema"]!=2 or len(raw["times"])!=4:
                raise RuntimeError("Historical fixture not schema 2")
            # Historical automation was enabled; do not run the old app again.
            raw["automatic"]=True
            (root/"settings.json").write_text(json.dumps(raw,indent=2)+"\n",encoding="utf-8")
            before=fingerprint(root)
            wallpaper=get_wallpaper()
            startup=Startup(command_for(exe),*registry_backend())
            if startup.state()!="off": raise RuntimeError("Existing startup entry")
            startup.set_enabled(True)
            install_setup(new,new_meta,"CANDIDATE_UPGRADE_INSTALLED",legacy_guide=legacy_guide)
            if startup.state()!="on": raise RuntimeError("Upgrade lost startup opt-in")
            evidence["screenshots"].append(launch(exe,env,out,"upgraded",sha(new)))
            settings=load_settings(root)
            if settings.automatic or settings.theme!=raw["theme"] or settings.display_mode!="fill":
                raise RuntimeError("Unsafe or lossy historical migration")
            if settings.schedule.times!=("00:00","05:15","09:10","12:00","17:30","21:20"):
                raise RuntimeError("Historical phase boundaries lost")
            if fingerprint(root)!=before or get_wallpaper()!=wallpaper:
                raise RuntimeError("Upgrade changed historical bytes or wallpaper without consent")
            name,images=originals(root,settings.theme)
            if name!="Legacy installed theme" or set(images)!=set(LEGACY_PHASES):
                raise RuntimeError("Historical originals lost")
            try:
                require_complete(root,settings.theme)
            except ValueError:
                pass
            else:
                raise RuntimeError("Historical four-image theme incorrectly active")
            evidence["checks"]+=["HISTORICAL_BYTES_PRESERVED","MIGRATED_SIX_BOUNDARIES_PAUSED","LEGACY_REQUIRES_COMPLETION","STARTUP_OPT_IN_PRESERVED","WALLPAPER_UNCHANGED"]
            run([install/"unins000.exe","/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART"],env)
            deadline=time.monotonic()+20
            while exe.exists() and time.monotonic()<deadline: time.sleep(.2)
            if exe.exists() or startup.state()!="off" or fingerprint(root)!=before:
                raise RuntimeError("Uninstall after upgrade failed preservation")
            evidence["checks"].append("UPGRADED_UNINSTALL_PRESERVED")
        finally:
            if startup is not None and startup.state()=="on": startup.set_enabled(False)
            (out/"upgrade-evidence.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print("CROSS_VERSION_UPGRADE_PASS",new_meta["version"],flush=True)

if __name__=="__main__": main()
