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
from tools.native_legacy_manifest import obsolete
from tools.published_baseline import load_receipt
from tools.native_notice_bundle import verify_packaged,read_json
from tools.stage_webview_bundle import MANIFEST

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
    parser.add_argument("--published",type=Path,help="Exact GitHub release metadata and official v0.2.5 binary")
    parser.add_argument("--published-receipt",type=Path)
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
    rebuild_receipt=baseline/"dist/setup/setup-build.json"
    binding=new_meta.get("legacy_migration")
    if not binding or binding["source"]!=BASELINE or binding["setup_sha256"]!=sha(old) or binding["receipt_sha256"]!=sha(baseline/"dist/setup/setup-build.json") or binding["count"]!=len(obsolete(old_meta,new_meta["bundle"])):
        raise ValueError("Candidate does not bind the installed historical baseline")
    published=None
    if args.published is not None:
        if args.published_receipt is None:raise ValueError("Published installed receipt required")
        old,old_meta=load_receipt(args.published_receipt,rebuild_receipt,args.published)
        published=old_meta["published"]
        if binding.get("published")!={"setup_sha256":sha(old),"receipt_sha256":sha(args.published_receipt)}:
            raise ValueError("Candidate does not bind exact published installed inventory")
    elif args.published_receipt is not None:raise ValueError("Published asset directory required")
    retirement=obsolete(old_meta,new_meta["bundle"])
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    evidence={"scope":"published stable v0.2.5 asset checked against independently captured installed receipt" if published else "stable v0.2.5 source rebuild; not published asset",
              "published":published,
              "baseline":BASELINE,"candidate":source,"old_setup_sha256":sha(old),"new_setup_sha256":sha(new),"checks":{}}
    with tempfile.TemporaryDirectory(prefix="shiftme-native-upgrade-") as tmp:
        stage=Path(tmp);local=stage/"LocalAppData";root=local/"ShiftMe"
        install=stage/"Installed ShiftMe";exe=install/"ShiftMe.exe"
        quarantine=install.with_name(install.name+".legacy-v025")
        env={**os.environ,"LOCALAPPDATA":str(local)}
        expected=None;startup=None
        def setup_command(path,label):
            return [str(path),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/TASKS=",f"/DIR={install}",f"/LOG={out/(label+'.log')}"]
        def setup_run(path,label):
            run(setup_command(path,label),env)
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
            # A changed known legacy file must block installation before
            # anything is moved or the previous executable is overwritten.
            changed=install/retirement[0]["path"]
            original=changed.read_bytes()
            changed.write_bytes(original+b"fixture modification")
            changed_tree=scan(install)
            try:
                rejected=subprocess.run(setup_command(new,"modified-legacy-rejected"),env=env,timeout=180)
                if rejected.returncode==0 or scan(install)!=changed_tree or quarantine.exists():
                    raise RuntimeError("Modified legacy file did not fail closed")
                evidence["checks"]["modified_legacy_rejected_without_changes"]=True
            finally:
                changed.write_bytes(original)
            # Unowned bytes in the old namespace are never moved or deleted.
            foreign=install/"_internal"/"owner-fixture-not-in-manifest.txt"
            if foreign.exists():raise RuntimeError("Fixture collision")
            foreign.write_bytes(b"unowned owner fixture")
            setup_run(new,"native-upgrade")
            if foreign.read_bytes()!=b"unowned owner fixture":
                raise RuntimeError("Unowned file changed during migration")
            evidence["checks"]["unowned_file_preserved"]=True
            foreign.unlink() # only remove the test's own sentinel, not installer residue
            if scan(quarantine)!=sorted(retirement,key=lambda r:r["path"]):
                raise RuntimeError("Quarantine did not retain every exact obsolete file")
            evidence["checks"]["quarantined_exact_files"]=len(retirement)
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
            distribution=verify_packaged(install,read_json(install/MANIFEST))
            if distribution!=new_meta["distribution_integrity"]:raise RuntimeError("Upgraded notices differ")
            evidence["checks"]["distribution_integrity"]=distribution
            setup_run(new,"native-reinstall-after-migration")
            verify_installed(install,new_meta["bundle"],new_meta["installed_static"])
            if verify_packaged(install,read_json(install/MANIFEST))!=distribution:raise RuntimeError("Reinstalled notices differ")
            if scan(quarantine)!=sorted(retirement,key=lambda r:r["path"]):
                raise RuntimeError("Retry changed historical quarantine")
            evidence["checks"]["idempotent_reinstall"]=True
            run([install/"unins000.exe","/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART"],env)
            deadline=time.monotonic()+30
            while exe.exists() and time.monotonic()<deadline:time.sleep(.2)
            if exe.exists() or startup.state()!="off" or permanent(root)!=before:
                raise RuntimeError("Upgrade uninstall changed profile or startup")
            if scan(quarantine)!=sorted(retirement,key=lambda r:r["path"]):
                raise RuntimeError("Uninstall changed historical quarantine")
            evidence["checks"]["uninstall_preserved"]=True
        finally:
            if startup is not None and startup.state()=="on":startup.set_enabled(False)
            (out/"native-upgrade.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print("NATIVE_PUBLISHED_UPGRADE_PASS" if published else "NATIVE_HISTORICAL_UPGRADE_PASS",flush=True)

if __name__=="__main__":main()
