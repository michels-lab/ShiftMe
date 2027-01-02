"""Attest the actual official v0.2.5 installer, separately from a rebuild.

Only a clean, isolated hosted installation of the pinned repository asset
can produce the published installed-tree receipt. Rebuilt source inventory
defines the expected path set and static legal files, not executable hashes.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from shiftme.updates import parse_release,release_asset_url,unique,MAX_JSON
from tools.installed_inventory import sha,scan,manifest_map,verify_installed,INNO,STATIC

TAG="v0.2.5"
NAME="ShiftMe-Setup-v0.2.5.exe"
SOURCE="33a2ee9a042b1e13b772e30258ec7aac182448da"
ASSET_SHA256="3e0eb1b13b007ea67c64f095478adf67491a60f5810b7396f87180b8e00d471d"
ASSET_SIZE=336355608
SCHEMA="shiftme-published-baseline-v1"

def metadata(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_JSON:
        raise ValueError("Missing or oversized published release metadata")
    obj=json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=unique)
    release=parse_release(obj,current="0.0.0")
    if obj.get("tag_name")!=TAG or release.latest!="0.2.5" or release.asset_name!=NAME:
        raise ValueError("Exact stable v0.2.5 release asset required")
    release_asset_url(release)
    return release

def checked_published(directory):
    directory=Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Invalid published baseline directory")
    receipt=directory/"release.json"
    release=metadata(receipt)
    if (release.asset_sha256,release.asset_size)!=(ASSET_SHA256,ASSET_SIZE):
        raise ValueError("Official historical release differs from pinned public asset")
    asset=directory/NAME
    if asset.is_symlink() or not asset.is_file() or asset.stat().st_size!=release.asset_size or sha(asset)!=release.asset_sha256:
        raise ValueError("Published historical asset bytes differ from GitHub release digest")
    return asset,{"tag":TAG,"asset_name":NAME,"asset_sha256":release.asset_sha256,
                  "asset_size":release.asset_size,"release_metadata_sha256":sha(receipt),
                  "scope":"repository asset integrity; not Authenticode signer approval"}

def observed_inventory(rows,rebuild):
    if rebuild.get("schema")!="shiftme-setup-build-v1" or rebuild.get("source_commit")!=SOURCE or rebuild.get("version")!="0.2.5":
        raise ValueError("Exact v0.2.5 source rebuild receipt required")
    expected=manifest_map(rebuild["bundle"])
    static=manifest_map(rebuild["installed_static"])
    if set(static)!={p.casefold() for p in STATIC}:
        raise ValueError("Incomplete historical legal inventory")
    allowed={p.casefold() for p in INNO}
    actual=manifest_map(rows)
    if set(expected)&(set(static)|allowed):
        raise ValueError("Historical inventory collision")
    observed=set(actual)-allowed-set(static)
    if observed!=set(expected):
        missing=sorted(set(expected)-observed)
        unexpected=sorted(observed-set(expected))
        raise ValueError(f"Published payload path set differs: missing={missing[:12]}, unexpected={unexpected[:12]}")
    if not {"unins000.exe","unins000.dat"}<=set(actual):
        raise ValueError("Missing published installer lifecycle files")
    if any(actual.get(key)!=row for key,row in static.items()):
        raise ValueError("Published legal text differs from source-bound legal inventory")
    bundle=[actual[key] for key in sorted(expected)]
    changed=[key for key in sorted(expected) if actual[key]!=expected[key]]
    return bundle,list(static.values()),changed

def receipt_for(directory,rebuild_path,out):
    if os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("Published receipt requires isolated hosted Windows")
    asset,identity=checked_published(directory)
    rebuild_path=Path(rebuild_path).resolve(strict=True)
    rebuild=json.loads(rebuild_path.read_text(encoding="utf-8"))
    if sha(rebuild_path.parent/"ShiftMe-Setup.exe")!=rebuild["setup_sha256"]:
        raise ValueError("Rebuilt baseline receipt mismatch")
    out=Path(out).resolve()
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="shiftme-published-inventory-") as tmp:
        stage=Path(tmp)
        local=stage/"LocalAppData"; install=stage/"Installed ShiftMe"
        env={**os.environ,"LOCALAPPDATA":str(local)}
        subprocess.run([str(asset),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/TASKS=",f"/DIR={install}",f"/LOG={out/'capture-install.log'}"],env=env,timeout=240,check=True)
        try:
            rows=scan(install)
            bundle,static,changed=observed_inventory(rows,rebuild)
            verify_installed(install,bundle,static)
            if (local/"ShiftMe").exists():
                raise ValueError("Historical inventory capture created a user profile")
            receipt={"schema":SCHEMA,"source_commit":SOURCE,"version":"0.2.5",
                     "setup_sha256":identity["asset_sha256"],"published":identity,
                     "rebuild_receipt_sha256":sha(rebuild_path),
                     "bundle":bundle,"installed_static":static,"different_from_rebuild":changed}
        finally:
            subprocess.run([str(install/"unins000.exe"),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART"],env=env,timeout=240,check=True)
            deadline=time.monotonic()+30
            while (install/"ShiftMe.exe").exists() and time.monotonic()<deadline:time.sleep(.2)
            if (install/"ShiftMe.exe").exists():raise ValueError("Published capture uninstall did not complete")
    checked_published(directory)
    (out/"published-installed.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print("PUBLISHED_INSTALLED_INVENTORY_PASS",len(bundle),"changed from rebuild",len(changed),flush=True)
    return receipt

def load_receipt(path,rebuild_path,directory):
    path=Path(path); rebuild_path=Path(rebuild_path)
    asset,identity=checked_published(directory)
    receipt=json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique)
    if (receipt.get("schema")!=SCHEMA or receipt.get("source_commit")!=SOURCE or receipt.get("version")!="0.2.5"
        or receipt.get("setup_sha256")!=identity["asset_sha256"] or receipt.get("published")!=identity
        or receipt.get("rebuild_receipt_sha256")!=sha(rebuild_path)):
        raise ValueError("Published installed receipt provenance differs")
    rebuild=json.loads(rebuild_path.read_text(encoding="utf-8"))
    generated=[{"path":name,"bytes":0,"sha256":"0"*64} for name in ("unins000.exe","unins000.dat")]
    bundle,static,changed=observed_inventory(receipt["bundle"]+receipt["installed_static"]+generated,rebuild)
    if bundle!=receipt["bundle"] or static!=receipt["installed_static"] or changed!=receipt["different_from_rebuild"]:
        raise ValueError("Published installed receipt structure differs")
    return asset,receipt

def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--metadata",type=Path)
    mode.add_argument("--capture",type=Path)
    parser.add_argument("--rebuild-receipt",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    if args.metadata:
        result=metadata(args.metadata)
        if (result.asset_sha256,result.asset_size)!=(ASSET_SHA256,ASSET_SIZE):raise ValueError("Published asset changed")
        print("PUBLISHED_BASELINE_METADATA_PASS",result.asset_sha256,result.asset_size,flush=True)
    else:
        if not args.rebuild_receipt or not args.out:parser.error("capture requires --rebuild-receipt and --out")
        receipt_for(args.capture,args.rebuild_receipt,args.out)

if __name__=="__main__":main()
