"""Bind hosted historical acceptance to the real published stable asset.

A GitHub asset digest establishes exact repository bytes, not signer approval.
The historical installer may be executed only by the existing hosted smoke
test, and only after its installed tree matches the reconstructed receipt.
"""
import argparse
import json
from pathlib import Path
from shiftme.updates import parse_release,release_asset_url,unique,MAX_JSON
from tools.installed_inventory import sha

TAG="v0.2.5"
NAME="ShiftMe-Setup-v0.2.5.exe"

def metadata(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_JSON:
        raise ValueError("Missing or oversized published release metadata")
    obj=json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique)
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
    asset=directory/NAME
    if asset.is_symlink() or not asset.is_file() or asset.stat().st_size!=release.asset_size or sha(asset)!=release.asset_sha256:
        raise ValueError("Published historical asset bytes differ from GitHub release digest")
    return asset,{"tag":TAG,"asset_name":NAME,"asset_sha256":release.asset_sha256,
                  "asset_size":release.asset_size,"release_metadata_sha256":sha(receipt),
                  "scope":"repository asset integrity; not Authenticode signer approval"}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--metadata",type=Path,required=True)
    args=parser.parse_args()
    result=metadata(args.metadata)
    print("PUBLISHED_BASELINE_METADATA_PASS",result.asset_sha256,result.asset_size,flush=True)

if __name__=="__main__":main()
