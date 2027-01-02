"""Actual Setup install/reinstall/uninstall gate; disposable hosted Windows only."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import create_theme
from shiftme.startup import Startup,command_for,registry_backend
from tools.build_windows_setup import sha
from tools.installed_inventory import verify_installed
from tools.distribution_integrity import verify as verify_distribution
from tools.windows_package_smoke import wait_window,capture,user,find_window,open_about,exercise_included_world,capture_navigation,position_home,observe_startup,exercise_window_restore,observe_dashboard_reveal,process_memory_snapshot
from tools.windows_packaged_startup import exercise_startup
from tools.windows_installed_resume import exercise_resume
from tools.windows_profile_continuity import fingerprint

def run(cmd,env,timeout=180):
    p=subprocess.run([str(x) for x in cmd],env=env,timeout=timeout)
    if p.returncode!=0:
        raise RuntimeError(f"Process exited {p.returncode}: {Path(cmd[0]).name}")

def installed_files(install,manifest,static=None,**options):
    return verify_installed(install,manifest,static,**options)

def launch(exe,env,out,stage,digest):
    p=subprocess.Popen([str(exe)],cwd=exe.parent,env=env)
    try:
        home=wait_window(p,"ShiftMe",45)
        time.sleep(2)
        if p.poll() is not None:
            raise RuntimeError("Installed process did not remain alive")
        position_home(home,680,720)
        time.sleep(1)
        shot=capture(home,out,"home",stage,digest)
        if not user.PostMessageW(home,0x0010,0,0) or p.wait(timeout=30)!=0:
            raise RuntimeError("Installed app did not exit cleanly")
        return shot
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=10)

def capture_installed_views(exe,env,out,digest,source):
    """Capture Home/Library/About from the SAME installed Setup at two viewports."""
    started=time.perf_counter()
    process=subprocess.Popen([str(exe)],cwd=exe.parent,env=env)
    images=[]
    try:
        splash=observe_startup(process,out,"installed",digest)
        if splash:
            images.append(splash)
        home,first_frame=observe_dashboard_reveal(process,out,"installed",digest,started)
        metrics=exercise_window_restore(home,out,"installed",digest)
        metrics["startup_first_observed"]=first_frame
        metrics["memory_after_restore"]=process_memory_snapshot(process.pid)
        (out/"window-restore-metrics.json").write_text(json.dumps(metrics,indent=2)+"\n",encoding="utf-8")
        for viewport,w,h in (("compact",680,720),("wide",840,740)):
            position_home(home,w,h)
            time.sleep(1)
            home_shot=capture(home,out,"home",viewport,digest)
            images.append(home_shot)
            images.extend(capture_navigation(home,out,viewport,digest,home_shot))
            about=open_about(process,home)
            images.append(capture(about,out,"about",viewport,digest))
            if not user.PostMessageW(about,0x0010,0,0):
                raise RuntimeError("Cannot close installed About")
            until=time.monotonic()+5
            while find_window(process.pid,"Acerca de ShiftMe") and time.monotonic()<until:
                time.sleep(.1)
            if find_window(process.pid,"Acerca de ShiftMe"):
                raise RuntimeError("Installed About did not close")
        if not user.PostMessageW(home,0x0010,0,0) or process.wait(timeout=30)!=0:
            raise RuntimeError("Installed visual-validation process did not exit")
    finally:
        if process.poll() is None:
            process.kill(); process.wait(timeout=10)
    for shot in images:
        shot["capture_method"]="installed-windows-desktop"
    manifest={"schema":"michelslab-rendered-ui-v1","source_commit":source,
              "artifact_sha256":{"desktop":digest},"screenshots":images,
              "splash_capture":"captured" if splash else "missed-fast-startup"}
    (out/"visual-evidence.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    return images

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--setup",type=Path,required=True)
    cli.add_argument("--manifest",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    if os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise SystemExit("Hosted Windows disposable runner only")
    setup=args.setup.resolve(strict=True)
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    build=json.loads(args.manifest.read_text(encoding="utf-8"))
    digest=sha(setup)
    if build["schema"]!="shiftme-setup-build-v1" or build["source_commit"]!=os.environ.get("CANDIDATE_SHA",os.environ.get("GITHUB_SHA")) or build["setup_sha256"]!=digest:
        raise ValueError("Build/source artifact binding mismatch")
    evidence={"schema":"shiftme-installed-lifecycle-v1","source_commit":build["source_commit"],"setup_sha256":digest,"checks":[],"screenshots":[]}
    with tempfile.TemporaryDirectory(prefix="shiftme-installed-") as tmp:
        stage=Path(tmp)
        profile=stage/"profile"; profile.mkdir()
        install=stage/"Installed ShiftMe"
        root=profile/"ShiftMe"
        env={**os.environ,"LOCALAPPDATA":str(profile)}
        images={p:scene(p,32,18) for p in PHASES}
        ident=create_theme(root,"Installed continuity",images)
        expected=Settings(theme=ident,automatic=False,display_mode="fill")
        save_settings(root,expected)
        before=fingerprint(root)
        def preserved():
            if fingerprint(root)!=before or load_settings(root)!=expected:
                raise RuntimeError("Permanent profile data changed")
        def setup_run(label):
            run([setup,"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/TASKS=",f"/DIR={install}","/LANG="+("spanish" if label=="INSTALL" else "english"),f"/LOG={out/(label+'.log')}"],env)
            checked=installed_files(install,build["bundle"],build["installed_static"])
            evidence.setdefault("exact_installed_tree",{})[label]=checked
            print("EXACT_INSTALLED_TREE_PASS",label,checked,flush=True)
            # Verify only the bundle portion of the installed tree; generated
            # installer files and separately bound EULA files are not bundled.
            distribution=verify_distribution(install,build["bundle"])
            if distribution!=build["distribution_integrity"]:
                raise RuntimeError("Installed distribution evidence differs from build")
            evidence.setdefault("distribution_integrity",{})[label]=distribution
            print("EXACT_INSTALLED_DISTRIBUTION_PASS",label,distribution["notice_count"],flush=True)
            from tools.personal_worlds_bundle import verify_packaged, ROOT
            included_count=verify_packaged(ROOT/"build"/"personal-worlds",install)
            evidence.setdefault("included_worlds",{})[label]=included_count
            print("INSTALLED_LIVING_WORLDS_PASS",label,included_count,flush=True)
            for name,expected_hash in (("LICENSE.txt",build["license_sha256"]),("LICENSE.es.txt",build["localized_license_sha256"]["es"]),("LICENSE.en.txt",build["localized_license_sha256"]["en"])):
                if sha(install/name)!=expected_hash:
                    raise RuntimeError("Installed license differs: "+name)
            preserved()
            evidence["checks"].append(label+"_PASS")
        exe=install/"ShiftMe.exe"
        startup=None
        try:
            setup_run("INSTALL")
            included_profile=stage/"included-profile"; included_profile.mkdir()
            evidence["included_world_selection"]=exercise_included_world(exe,included_profile,out,digest)
            evidence["screenshots"].append(launch(exe,env,out,"installed",digest))
            evidence["checks"].append("LAUNCH_PASS")
            evidence["screenshots"].extend(capture_installed_views(exe,env,out,digest,build["source_commit"]))
            evidence["checks"].extend(["INSTALLED_HOME_ABOUT_TWO_VIEWPORTS_PASS","INSTALLED_LIBRARY_TWO_VIEWPORTS_PASS","INSTALLED_SCHEDULE_TWO_VIEWPORTS_PASS"])
            evidence["startup_lifecycle"]=exercise_startup(exe,profile,wait_window,find_window,
                lambda pid:find_window(pid,"ShiftMe tray",visible=False),user.PostMessageW)
            evidence["native_message_lifecycle"]=exercise_resume(exe,stage,out,digest)
            preserved()
            startup=Startup(command_for(exe),*registry_backend())
            if startup.state()!="off":
                raise RuntimeError("Existing startup entry; refusing fixture mutation")
            startup.set_enabled(True)
            setup_run("REINSTALL")
            if startup.state()!="on":
                raise RuntimeError("Reinstall changed opt-in startup")
            evidence["screenshots"].append(launch(exe,env,out,"reinstalled",digest))
            preserved()
            uninstaller=install/"unins000.exe"
            if not uninstaller.is_file():
                raise RuntimeError("Uninstaller missing")
            run([uninstaller,"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART",f"/LOG={out/'uninstall.log'}"],env)
            deadline=time.monotonic()+20
            while exe.exists() and time.monotonic()<deadline:
                time.sleep(.2)
            if exe.exists() or startup.state()!="off":
                raise RuntimeError("Uninstall failed to remove app/owned startup")
            preserved()
            evidence["checks"].extend(["UNINSTALL_PASS","PROFILE_PRESERVED_PASS","OWNED_STARTUP_CLEANUP_PASS"])
        finally:
            if startup is not None and startup.state()=="on":
                startup.set_enabled(False)
            (out/"installed-lifecycle.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print("INSTALLED_LIFECYCLE_PASS",digest)

if __name__=="__main__":
    main()
