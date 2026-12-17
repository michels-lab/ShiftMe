"""Real Authenticode and actual protected Setup handoff, hosted fixture only.
The ephemeral CI certificate is not an approved production signer.
"""
import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import time
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import create_theme,originals
from shiftme.full_backup import inspect_library
from shiftme.updates import RELEASES,SIGNER_SHA256,authenticode,verify_installer,installer_identity,official_setup_name,parse_release,release_asset_url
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
    name=official_setup_name(build["version"])
    if name!=build["official_asset_name"] or name!=a.setup.name:
        raise RuntimeError("Official signed Setup filename mismatch")
    tag="v"+build["version"]
    # Real signed bytes exercise the same public metadata parser as discovery,
    # without creating a public release or claiming production signing.
    release=parse_release({"tag_name":tag,"html_url":RELEASES+"/tag/"+tag,
        "draft":False,"prerelease":False,"assets":[{"name":name,"state":"uploaded",
        "size":a.setup.stat().st_size,"digest":"sha256:"+sha(a.setup),
        "browser_download_url":RELEASES+"/download/"+tag+"/"+name}]},"0.1.0")
    release_asset_url(release)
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
        with tempfile.TemporaryDirectory(prefix="shiftme-release-contract-") as fixture:
            unsigned=Path(fixture)/name
            shutil.copyfile(a.unsigned,unsigned)
            check("UNSIGNED_REFUSED",lambda:refuses(lambda:verify_installer(unsigned,replace(release,asset_sha256=sha(unsigned),asset_size=unsigned.stat().st_size),signer_pin=a.pin)))
            wrong=Path(fixture)/official_setup_name("9.9.9")
            shutil.copyfile(a.setup,wrong)
            wrong_release=replace(release,latest="9.9.9",page=RELEASES+"/tag/v9.9.9",asset_name=wrong.name)
            check("WRONG_RELEASE_VERSION_REFUSED",lambda:refuses(lambda:verify_installer(wrong,wrong_release,signer_pin=a.pin)))
        proof["checks"].append("CANONICAL_PUBLIC_ASSET_CONTRACT_PASS")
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
            # Exercise the actual verified download pipeline against the real
            # ephemeral signed Setup bytes. The transport is a local fixture:
            # no public release, live CDN, or production signer is assumed.
            from email.message import Message
            from unittest.mock import patch
            from urllib.error import HTTPError
            from shiftme.update_download import download_candidate,release_url
            import io
            cdn="https://release-assets.githubusercontent.com/fixture/"+name
            calls=[]
            class LocalAssetResponse:
                status=200
                def __init__(self):
                    self.handle=a.setup.open("rb")
                    self.headers=Message()
                    self.headers["Content-Length"]=str(release.asset_size)
                def geturl(self):
                    return cdn
                def read(self,n):
                    return self.handle.read(n)
                def __enter__(self):
                    return self
                def __exit__(self,*args):
                    self.handle.close()
            def fixture_open(request,timeout):
                calls.append(request.full_url)
                if request.get_header("Authorization") is not None:
                    raise RuntimeError("Unexpected credential in public asset request")
                if request.full_url==release_url(release):
                    headers=Message()
                    headers["Location"]=cdn
                    raise HTTPError(request.full_url,302,"fixture redirect",headers,io.BytesIO())
                if request.full_url==cdn:
                    return LocalAssetResponse()
                raise RuntimeError("Unexpected asset fixture origin")
            downloaded_backup=stage/"download-independent.shiftmelibrary"
            def retrieve(dest,release,progress):
                return download_candidate(dest,release,progress,open_url=fixture_open)
            with patch("shiftme.update_install.download_candidate",side_effect=retrieve):
                downloaded=prepare(root,release,None,downloaded_backup,signer_pin=a.pin,current="0.1.0")
            if calls!=[release_url(release),cdn] or sha(downloaded.installer)!=release.asset_sha256 or inspect_library(downloaded_backup,with_receipt=True)[2]!=downloaded.backup_sha256 or fingerprint(root)!=before:
                raise RuntimeError("Verified signed download or backup continuity mismatch")
            proof["download_fixture_backup_sha256"]=downloaded.backup_sha256
            proof["checks"].append("REAL_SIGNED_DOWNLOAD_FIXTURE_PREPARED")
            discard(root,prepared)
            prepared=downloaded
            env={**os.environ,"LOCALAPPDATA":str(root.parent)}
            launches=[]
            def launch_setup(argv,**kwargs):
                launches.append(argv)
                # Test-only arguments: execute the protected real installer
                # against isolated paths without a human in the hosted runner.
                return subprocess.Popen(argv+["/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/TASKS=",f"/DIR={install}",f"/LOG={out/'signed-install.log'}"],env=env,**kwargs)
            process=handoff(root,prepared,signer_pin=a.pin,current="0.1.0",launch=launch_setup)
            try:
                if process.wait(timeout=180)!=0 or len(launches)!=1:
                    raise RuntimeError("Actual protected signed Setup failed")
            finally:
                if process.poll() is None: process.kill(); process.wait(timeout=10)
            proof["exact_installed_tree"]=installed_files(install,build["bundle"],build["installed_static"])
            print("SIGNED_EXACT_INSTALLED_TREE_PASS",proof["exact_installed_tree"],flush=True)
            from tools.distribution_integrity import verify as verify_distribution
            distribution=verify_distribution(install,build["bundle"])
            if distribution!=build["distribution_integrity"]:
                raise RuntimeError("Signed installation distribution differs from exact build")
            proof["distribution_integrity"]=distribution
            proof["checks"].append("SIGNED_INSTALLED_DISTRIBUTION_PASS")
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
            if not backup.is_file() or not downloaded_backup.is_file() or prepared.installer.exists():
                raise RuntimeError("Discard damaged independent backup")
            proof["checks"].extend(["INSTALLED_LAUNCH","UNINSTALL_PROFILE_PRESERVED","STAGING_DISCARDED_BACKUP_RETAINED"])
    finally:
        (out/"signed-handoff-evidence.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
    print("REAL_EPHEMERAL_SIGNED_HANDOFF_PASS",flush=True)

if __name__=="__main__": main()
