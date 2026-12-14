"""Real Authenticode and actual protected Setup handoff, hosted fixture only.
The ephemeral CI certificate is not an approved production signer.
"""
import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import create_theme,originals
from shiftme.full_backup import inspect_library
from shiftme.updates import Release,RELEASES,SIGNER_SHA256,authenticode,verify_installer,installer_identity
from shiftme.update_install import prepare,handoff,discard
from tools.build_windows_setup import sha
from tools.windows_installed_smoke import installed_files,launch,run
from tools.windows_profile_continuity import fingerprint

def refuses(fn):
    try:
        fn()
    except (ValueError,OSError,subprocess.SubprocessError):
        return
    raise RuntimeError("Unsafe fixture was accepted")

def main():
    p=argparse.ArgumentParser()
    for field in ("setup","unsigned","manifest","out"):
        p.add_argument("--"+field,type=Path,required=True)
    p.add_argument("--pin",required=True)
    a=p.parse_args()
    if os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or SIGNER_SHA256 is not None:
        raise SystemExit("Disposable Windows fixture only; no production pin")
    build=json.loads(a.manifest.read_text(encoding="utf-8"))
    if build["source_commit"]!=os.environ["CANDIDATE_SHA"] or sha(a.unsigned)!=build["setup_sha256"]:
        raise RuntimeError("Source-bound unsigned artifact mismatch")
    release=Release("available",build["version"],RELEASES+"/tag/v"+build["version"],a.setup.name,sha(a.setup),a.setup.stat().st_size)
    out=a.out.resolve(); out.mkdir(parents=True,exist_ok=False)
    proof={"source":build["source_commit"],"unsigned_sha256":sha(a.unsigned),"signed_fixture_sha256":release.asset_sha256,"fixture_signer_sha256":a.pin,"production_signer":False,"checks":[]}
    def check(label,fn):
        fn(); proof["checks"].append(label)
    try:
        proof["observed_unsigned_identity"]=installer_identity(a.unsigned)
        proof["observed_signed_identity"]=installer_identity(a.setup)
        print("NATIVE_PE_IDENTITY",repr(proof["observed_unsigned_identity"]),repr(proof["observed_signed_identity"]),"expected",repr(("ShiftMe",build["version"]+".0")),flush=True)
        actual_pin=authenticode(a.setup)
        if actual_pin!=a.pin: raise RuntimeError("Native signer fingerprint mismatch")
        proof["checks"].append("NATIVE_TRUST_AND_PIN_PASS")
        print("NATIVE_TRUST_AND_PIN_PASS",flush=True)
        check("REAL_AUTHENTICODE_PIN",lambda:verify_installer(a.setup,release,signer_pin=a.pin))
        check("PRODUCTION_DISABLED",lambda:refuses(lambda:verify_installer(a.setup,release)))
        check("WRONG_PIN_REFUSED",lambda:refuses(lambda:verify_installer(a.setup,release,signer_pin="0"*64)))
        check("WRONG_RELEASE_VERSION_REFUSED",lambda:refuses(lambda:verify_installer(a.setup,replace(release,latest="9.9.9"),signer_pin=a.pin)))
        check("UNSIGNED_REFUSED",lambda:refuses(lambda:verify_installer(a.unsigned,replace(release,asset_sha256=sha(a.unsigned),asset_size=a.unsigned.stat().st_size),signer_pin=a.pin)))
        with tempfile.TemporaryDirectory(prefix="shiftme-tamper-") as damaged:
            target=Path(damaged)/a.setup.name
            raw=bytearray(a.setup.read_bytes())
            # Modify a signed PE byte, not an excluded checksum/certificate field.
            offset=int.from_bytes(raw[0x3c:0x40],"little")+24
            raw[offset+2]^=1
            target.write_bytes(raw)
            altered=replace(release,asset_sha256=sha(target),asset_size=target.stat().st_size)
            check("TAMPER_REHASH_REFUSED",lambda:refuses(lambda:verify_installer(target,altered,signer_pin=a.pin)))
        with tempfile.TemporaryDirectory(prefix="shiftme-signed-handoff-") as tmp:
            stage=Path(tmp); root=stage/"profile"/"ShiftMe"; install=stage/"Installed ShiftMe"
            images={p:scene(p,32,18) for p in PHASES}
            ident=create_theme(root,"Signed fixture",images)
            expected=Settings(theme=ident,automatic=False,display_mode="fit")
            save_settings(root,expected)
            before=fingerprint(root)
            backup=stage/"independent.shiftmelibrary"
            prepared=prepare(root,release,a.setup,backup,signer_pin=a.pin,current="0.1.0")
            if inspect_library(backup,with_receipt=True)[2]!=prepared.backup_sha256 or fingerprint(root)!=before:
                raise RuntimeError("Verified independent backup or source continuity mismatch")
            proof["backup_sha256"]=prepared.backup_sha256
            proof["checks"].append("REAL_SIGNED_PREPARATION_BACKUP")
            env={**os.environ,"LOCALAPPDATA":str(root.parent)}
            launches=[]
            def launch_setup(argv,**kwargs):
                launches.append(argv)
                # Test-only arguments: execute the protected real installer
                # against isolated paths without a human in the hosted runner.
                return subprocess.Popen(argv+["/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/TASKS=",f"/DIR={install}",f"/LOG={out/'signed-install.log'}"],env=env,**kwargs)
            # The production handoff owns the app lock through process exit.
            # A test-only wait wrapper bounds the silent fixture execution.
            from shiftme.locking import exclusive,BusyError
            from tools.windows_packaged_startup import mutex_present
            class HostedProcess:
                def __init__(self,process):
                    self.process=process
                def wait(self):
                    try:
                        try:
                            with exclusive(root/"app.lock"):
                                raise RuntimeError("Competing app acquired the update-owned lock")
                        except BusyError:
                            proof["checks"].append("UPDATE_LIFETIME_APP_LOCK_HELD")
                        if mutex_present():
                            raise RuntimeError("Updater incorrectly advertised app presence")
                        rival=subprocess.run([sys.executable,"-m","shiftme","--background"],env=env,timeout=15)
                        if rival.returncode!=1 or mutex_present():
                            raise RuntimeError("Competing background launch entered updater-owned profile")
                        proof["checks"].append("COMPETING_BACKGROUND_STARTUP_REFUSED")
                        return self.process.wait(timeout=180)
                    finally:
                        if self.process.poll() is None:
                            self.process.kill()
                            self.process.wait(timeout=10)
            def guarded_launch(argv,**kwargs):
                return HostedProcess(launch_setup(argv,**kwargs))
            code=handoff(root,prepared,signer_pin=a.pin,current="0.1.0",launch=guarded_launch)
            if code!=0 or len(launches)!=1:
                raise RuntimeError("Actual protected signed Setup failed")
            with exclusive(root/"app.lock"):
                proof["checks"].append("UPDATE_LIFETIME_APP_LOCK_RELEASED")
            proof["exact_installed_tree"]=installed_files(install,build["bundle"],build["installed_static"])
            print("SIGNED_EXACT_INSTALLED_TREE_PASS",proof["exact_installed_tree"],flush=True)
            exe=install/"ShiftMe.exe"
            proof["checks"].append("PROTECTED_SIGNED_SETUP_INSTALLED")
            proof["screenshot"]=launch(exe,env,out,"signed-handoff",release.asset_sha256)
            if fingerprint(root)!=before or originals(root,ident)[1]!=images or load_settings(root)!=expected:
                raise RuntimeError("Signed fixture modified permanent profile")
            run([install/"unins000.exe","/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART"],env)
            deadline=time.monotonic()+20
            while exe.exists() and time.monotonic()<deadline: time.sleep(.2)
            if exe.exists() or fingerprint(root)!=before:
                raise RuntimeError("Signed fixture uninstall/preservation failed")
            discard(root,prepared)
            if not backup.is_file() or prepared.installer.exists():
                raise RuntimeError("Discard damaged independent backup")
            proof["checks"].extend(["INSTALLED_LAUNCH","UNINSTALL_PROFILE_PRESERVED","STAGING_DISCARDED_BACKUP_RETAINED"])
    finally:
        (out/"signed-handoff-evidence.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
    print("REAL_EPHEMERAL_SIGNED_HANDOFF_PASS",flush=True)

if __name__=="__main__": main()
