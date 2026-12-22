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
from shiftme.updates import official_setup_name, MAX_INSTALLER
from tools.installed_inventory import scan,row,safe_node,STATIC,INNO

ROOT=Path(__file__).resolve().parents[1]
APPROVAL="packaging/windows/license-approval.json"

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        while chunk:=f.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def approved_licenses(root):
    root=Path(root)
    names={"es":"LICENSE.es.txt","en":"LICENSE.en.txt"}
    def read(name):
        p=root/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size>1024*1024:
            raise ValueError("BLOCKED: missing/invalid approved legal input: "+name)
        return p.read_bytes()
    def unique(pairs):
        out={}
        for key,value in pairs:
            if key in out:
                raise ValueError("BLOCKED: duplicate receipt key")
            out[key]=value
        return out
    data=json.loads(read(APPROVAL).decode("utf-8"),object_pairs_hook=unique)
    fields={"schema","product","repository","profile","version","template_commit",
            "owner_approval_reference","license_sha256","localized_sha256"}
    if not isinstance(data,dict) or set(data)!=fields or type(data["schema"]) is not int or data["schema"]!=2:
        raise ValueError("BLOCKED: expected v2 approval receipt")
    if (data["product"],data["repository"],data["profile"])!=("ShiftMe","michels-lab/ShiftMe","personal-use"):
        raise ValueError("BLOCKED: wrong product or permission profile")
    for key,pattern in (("version",r"[0-9]+\.[0-9]+"),("template_commit",r"[0-9a-f]{40}"),("license_sha256",r"[0-9a-f]{64}")):
        if not isinstance(data[key],str) or not re.fullmatch(pattern,data[key]):
            raise ValueError("BLOCKED: malformed "+key)
    ref=data["owner_approval_reference"]
    if not isinstance(ref,str) or not ref.strip() or ref.strip().casefold() in {"pending","draft","tbd","todo","placeholder","unapproved"}:
        raise ValueError("BLOCKED: explicit owner approval reference required")
    local=data["localized_sha256"]
    if not isinstance(local,dict) or set(local)!=set(names):
        raise ValueError("BLOCKED: both language digests required")
    texts={}
    for lang,name in names.items():
        raw=read(name)
        text=raw.decode("utf-8")
        header="ShiftMe — "+("Acuerdo de licencia de usuario final" if lang=="es" else "End User License Agreement")
        version=("Versión " if lang=="es" else "Version ")+data["version"]
        if not text.startswith(header+"\n") or version not in text.splitlines()[:5] or len(text)<1500 or "\r" in text or "{{" in text or "}}" in text or "Michel Armando Duarte Flores" not in text or "Copyright" not in text or not text.endswith("\n"):
            raise ValueError("BLOCKED: incomplete or wrong-product "+lang+" license")
        if re.findall(r"(?m)^([0-9]+)\. [^\n]+$",text)!=[str(n) for n in range(1,18)]:
            raise ValueError("BLOCKED: missing full license sections")
        if not isinstance(local[lang],str) or hashlib.sha256(raw).hexdigest()!=local[lang]:
            raise ValueError("BLOCKED: "+lang+" license digest mismatch")
        texts[lang]=raw
    full=read("LICENSE.txt")
    if full!=texts["es"]+b"\n----------------------------------------\n\n"+texts["en"] or hashlib.sha256(full).hexdigest()!=data["license_sha256"]:
        raise ValueError("BLOCKED: canonical bilingual license mismatch")
    return data

def license_digest(root):
    return approved_licenses(root)["license_sha256"]

def bundle_manifest(bundle):
    bundle=safe_node(Path(bundle))
    if not bundle.is_dir() or not (bundle/"ShiftMe.exe").is_file() or not (bundle/"_internal").is_dir():
        raise ValueError("Expected normal PyInstaller onedir bundle")
    result=scan(bundle)
    if len(result)<2 or any(x["path"].casefold() in {n.casefold() for n in STATIC|INNO} for x in result):
        raise ValueError("Incomplete bundle or collision with installer-owned files")
    return result

def static_manifest(root):
    root=Path(root)
    sources={name:root/name for name in ("LICENSE.txt","LICENSE.es.txt","LICENSE.en.txt")}
    sources["TaskbarPinning.txt"]=root/"packaging/windows/TaskbarPinning.txt"
    return [row(sources[name],name) for name in sorted(sources)]

def compiler_identity(iscc):
    # Actual installed compiler and engine bytes, not an invented license grant.
    import pefile
    iscc=safe_node(Path(iscc))
    exe=pefile.PE(str(iscc),fast_load=True)
    try:
        exe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        fixed=exe.VS_FIXEDFILEINFO[0]
        version=".".join(str(n) for n in (fixed.FileVersionMS>>16,fixed.FileVersionMS&0xffff,
                         fixed.FileVersionLS>>16,fixed.FileVersionLS&0xffff))
    finally:
        exe.close()
    names=("ISCC.exe","ISCmplr.dll","ISPP.dll","Setup.e32","SetupLdr.e32","Default.isl")
    components=[row(iscc.parent/name,name) for name in names if (iscc.parent/name).is_file()]
    if not any(x["path"]=="ISCC.exe" for x in components) or not any(x["path"]=="ISCmplr.dll" for x in components):
        raise ValueError("Incomplete actual compiler provenance")
    return {"launcher_resource_version":version,"components":components,"status":"REDISTRIBUTION_REVIEW_REQUIRED"}

def engine_version(output):
    matches=re.findall(r"(?m)^Compiler engine version: Inno Setup ([0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?)\s*$",output)
    if len(matches)!=1:
        raise ValueError("Missing or ambiguous actual Inno compiler engine version")
    return matches[0]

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
        approval=approved_licenses(ROOT)
        digest=approval["license_sha256"]
        if args.check_only:
            print("APPROVED_LICENSE_INPUT_PRESENT",digest)
            return 0
        if os.name!="nt" or not args.iscc or not args.iscc.is_file():
            raise ValueError("Windows Inno Setup compiler required")
        verify_source(args.source)
        for rel in ("LICENSE.txt","LICENSE.es.txt","LICENSE.en.txt",APPROVAL):
            subprocess.run(["git","ls-files","--error-unmatch",rel],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
        bundle=args.bundle.resolve(strict=True)
        from tools.living_worlds_catalog_gate import verify_packaged_catalog
        verify_packaged_catalog(ROOT,bundle)
        manifest=bundle_manifest(bundle)
        from tools.distribution_integrity import verify as verify_distribution
        distribution=verify_distribution(bundle,manifest)
        static=static_manifest(ROOT)
        compiler=compiler_identity(args.iscc)
        output=ROOT/"dist/setup/ShiftMe-Setup.exe"
        if output.exists():
            raise ValueError("Refusing to reuse existing Setup output")
        cmd=[str(args.iscc),"/DAppVersion="+__version__,"/DBundleDir="+str(bundle),
             "/DVerifiedLicenseDigest="+digest,str(ROOT/"packaging/windows/ShiftMe.iss")]
        result=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace")
        print(result.stdout,flush=True)
        result.check_returncode()
        engine=engine_version(result.stdout)
        if not output.is_file() or bundle_manifest(bundle)!=manifest or static_manifest(ROOT)!=static or compiler_identity(args.iscc)!=compiler or approved_licenses(ROOT)!=approval or verify_distribution(bundle,manifest)!=distribution:
            raise ValueError("Setup or source inputs changed during build")
        size=output.stat().st_size
        if not 0<size<=MAX_INSTALLER:
            raise ValueError(f"Setup size {size} exceeds the official bounded updater contract ({MAX_INSTALLER})")
        print("SETUP_ASSET_SIZE_PASS",size,MAX_INSTALLER,flush=True)
        evidence={"schema":"shiftme-setup-build-v1","source_commit":args.source,
                  "version":__version__,"official_asset_name":official_setup_name(__version__),"setup_sha256":sha(output),"license_sha256":digest,"localized_license_sha256":approval["localized_sha256"],"license_version":approval["version"],"bundle":manifest,"installed_static":static,"distribution_integrity":distribution,"compiler":{**compiler,"engine_version":engine}}
        (output.parent/"setup-build.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
        print("EXACT_BUILD_INPUTS",len(manifest),len(static),engine,len(compiler["components"]),flush=True)
        print("SETUP_BUILD_PASS",evidence["setup_sha256"])
        return 0
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        print(str(exc),file=sys.stderr)
        return 3

if __name__=="__main__":
    raise SystemExit(main())
