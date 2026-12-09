"""Source-bound normal Setup builder; no license approval is invented."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from shiftme import __version__

ROOT=Path(__file__).resolve().parents[1]
APPROVAL="packaging/windows/license-approval.json"

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        while chunk:=f.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def license_digest(root):
    root=Path(root)
    path=root/"LICENSE.txt"
    receipt=root/APPROVAL
    for p in (path,receipt):
        if p.is_symlink() or not p.is_file() or p.stat().st_size>1024*1024:
            raise ValueError("BLOCKED: missing/invalid approved ShiftMe license or approval record: "+p.name)
    text=path.read_text(encoding="utf-8-sig")
    if len(text.strip())<300 or "shiftme" not in text.lower() or not ("copyright" in text.lower() or "©" in text):
        raise ValueError("BLOCKED: abbreviated or wrong-product license")
    data=json.loads(receipt.read_text(encoding="utf-8"))
    if not isinstance(data,dict) or set(data)!={"schema","product","license_sha256","owner_approval_reference"} or type(data["schema"]) is not int or data["schema"]!=1 or data["product"]!="ShiftMe":
        raise ValueError("BLOCKED: invalid approval record")
    if not isinstance(data["owner_approval_reference"],str) or not data["owner_approval_reference"].strip():
        raise ValueError("BLOCKED: explicit owner approval reference required")
    digest=sha(path)
    if data["license_sha256"]!=digest:
        raise ValueError("BLOCKED: license bytes differ from approved digest")
    return digest

def bundle_manifest(bundle):
    bundle=Path(bundle)
    if bundle.is_symlink() or not bundle.is_dir() or not (bundle/"ShiftMe.exe").is_file() or not (bundle/"_internal").is_dir():
        raise ValueError("Expected normal PyInstaller onedir bundle")
    result=[]
    for p in sorted(bundle.rglob("*")):
        if p.is_symlink():
            raise ValueError("Bundle symlink not permitted")
        if p.is_file():
            result.append({"path":p.relative_to(bundle).as_posix(),"sha256":sha(p),"bytes":p.stat().st_size})
    if len(result)<2:
        raise ValueError("Incomplete bundle")
    return result

def verify_source(source):
    if not re.fullmatch(r"[0-9a-f]{40}",source):
        raise ValueError("Exact source SHA required")
    actual=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    if actual!=source or subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=ROOT,text=True).strip():
        raise ValueError("Source checkout differs from candidate")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--check-only",action="store_true")
    parser.add_argument("--iscc",type=Path)
    parser.add_argument("--bundle",type=Path,default=ROOT/"dist/ShiftMe")
    parser.add_argument("--source",default=os.environ.get("GITHUB_SHA",""))
    args=parser.parse_args()
    try:
        digest=license_digest(ROOT)
        if args.check_only:
            print("APPROVED_LICENSE_INPUT_PRESENT",digest)
            return 0
        if os.name!="nt" or not args.iscc or not args.iscc.is_file():
            raise ValueError("Windows Inno Setup compiler required")
        verify_source(args.source)
        for rel in ("LICENSE.txt",APPROVAL):
            subprocess.run(["git","ls-files","--error-unmatch",rel],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
        bundle=args.bundle.resolve(strict=True)
        manifest=bundle_manifest(bundle)
        output=ROOT/"dist/setup/ShiftMe-Setup.exe"
        if output.exists():
            raise ValueError("Refusing to reuse existing Setup output")
        cmd=[str(args.iscc),"/DAppVersion="+__version__,"/DBundleDir="+str(bundle),
             "/DVerifiedLicenseDigest="+digest,str(ROOT/"packaging/windows/ShiftMe.iss")]
        subprocess.run(cmd,cwd=ROOT,check=True)
        if not output.is_file() or bundle_manifest(bundle)!=manifest or license_digest(ROOT)!=digest:
            raise ValueError("Setup or source inputs changed during build")
        evidence={"schema":"shiftme-setup-build-v1","source_commit":args.source,
                  "version":__version__,"setup_sha256":sha(output),"license_sha256":digest,"bundle":manifest}
        (output.parent/"setup-build.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
        print("SETUP_BUILD_PASS",evidence["setup_sha256"])
        return 0
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        print(str(exc),file=sys.stderr)
        return 3

if __name__=="__main__":
    raise SystemExit(main())
