"""Compile an internal native Setup for hosted acceptance, never publication.

Reuse the approved bilingual legal input, original Inno AppId and installer
lifecycle. Native redistribution/provenance adaptation remains a separate
release gate; this receipt is deliberately incompatible with the publisher.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
from shiftme import __version__
from tools.build_windows_setup import (ROOT,approved_licenses,verify_source,
    static_manifest,compiler_identity,engine_version,sha)
from tools.installed_inventory import scan,STATIC,INNO
from tools.stage_webview_bundle import verify

def build(bundle,iscc,source):
    if os.name!="nt":raise ValueError("Windows compiler required")
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("Internal hosted Setup acceptance only")
    verify_source(source)
    approval=approved_licenses(ROOT)
    bundle=Path(bundle).resolve(strict=True)
    iscc=Path(iscc).resolve(strict=True)
    native=verify(bundle)
    manifest=scan(bundle)
    if any(row["path"].casefold() in {p.casefold() for p in STATIC|INNO|{"TaskbarPinning.txt"}} for row in manifest):
        raise ValueError("Installer-owned filename collision")
    static=static_manifest(ROOT)
    compiler=compiler_identity(iscc)
    output=ROOT/"dist/setup/ShiftMe-Setup.exe"
    receipt=output.parent/"native-setup-build.json"
    if output.exists() or receipt.exists():raise ValueError("Refusing existing Setup")
    cmd=[str(iscc),"/DAppVersion="+__version__,"/DBundleDir="+str(bundle),
         "/DVerifiedLicenseDigest="+approval["license_sha256"],str(ROOT/"packaging/windows/ShiftMe.iss")]
    result=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace")
    print(result.stdout,flush=True)
    result.check_returncode()
    if (not output.is_file() or verify(bundle)!=native or scan(bundle)!=manifest or
            static_manifest(ROOT)!=static or approved_licenses(ROOT)!=approval or compiler_identity(iscc)!=compiler):
        raise ValueError("Inputs changed while compiling native Setup")
    evidence={"schema":"shiftme-native-internal-setup-v1","scope":"HOSTED_INTERNAL_ONLY_NOT_FOR_PUBLICATION",
              "source_commit":source,"version":__version__,"setup_sha256":sha(output),
              "license_sha256":approval["license_sha256"],"localized_license_sha256":approval["localized_sha256"],
              "bundle":manifest,"installed_static":static,
              "compiler":{**compiler,"engine_version":engine_version(result.stdout)},
              "distribution_status":"NATIVE_REDISTRIBUTION_AND_PROVENANCE_REVIEW_PENDING"}
    receipt.write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print("NATIVE_INTERNAL_SETUP_BUILD_PASS",evidence["setup_sha256"],len(manifest),flush=True)
    return evidence

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--bundle",type=Path,required=True)
    parser.add_argument("--iscc",type=Path,required=True)
    parser.add_argument("--source",required=True)
    args=parser.parse_args()
    build(args.bundle,args.iscc,args.source)

if __name__=="__main__":main()
