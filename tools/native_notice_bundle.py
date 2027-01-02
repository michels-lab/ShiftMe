"""Package verified upstream notices with the exact native payload.

No license approval is inferred. A separate immutable source manifest pins
the unmodified product binaries; the final native manifest includes all
notices and evidence, and Setup/installed verification covers the same bytes.
"""
import argparse
import json
from pathlib import Path
import shutil
from tools.stage_webview_bundle import MANIFEST,digest,inventory,verify
from tools.installed_inventory import safe_rel
from tools.notice_coverage import MAX_NOTICES,MAX_NOTICE

FOLDER="third-party-notices"
REPORTS=("native-distribution.json","native-provenance.json","python-embedded.json")
SOURCE_MANIFEST="source-bundle.json"
MAX_REPORT=32*1024*1024

def read_json(path):
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_REPORT:
        raise ValueError("Missing or oversized native evidence")
    return json.loads(path.read_text(encoding="utf-8"))

def validate_evidence(source,report_dir,notices):
    raw=read_json(source)
    report=read_json(report_dir/REPORTS[0])
    native=read_json(report_dir/REPORTS[1])
    embedded=read_json(report_dir/REPORTS[2])
    if (report.get("schema")!="shiftme-native-distribution-evidence-v1" or
        report.get("status")!="REVIEW_REQUIRED_NOT_REDISTRIBUTION_CLEARANCE" or
        report.get("bundle_manifest_sha256")!=digest(source)):
        raise ValueError("Native evidence source binding differs")
    expected={path:row for path,row in raw["files"].items() if Path(path).suffix.casefold() in (".exe",".dll",".pyd")}
    actual={r["path"]:{"bytes":r["bytes"],"sha256":r["sha256"]} for r in native["binaries"]}
    summary=native["summary"]
    if (len(actual)!=len(native["binaries"]) or actual!=expected or summary!=report["native_summary"] or
        summary.get("unresolved_imports")!=0 or summary.get("ambiguous_imports")!=0 or
        summary.get("native_files")!=len(expected) or embedded["classification_counts"]!=report["embedded_summary"]):
        raise ValueError("Exact native inventory and resolved PE imports required")
    rows=report["notice_files"]
    if not isinstance(rows,list) or not 0<len(rows)<=MAX_NOTICES:
        raise ValueError("Missing/bounded notice evidence required")
    seen=set()
    for row in rows:
        name=safe_rel(row["file"])
        parts=name.split("/")
        if len(parts)!=2 or parts[0]!=row["component"] or name.casefold() in seen:
            raise ValueError("Invalid or duplicate notice path")
        seen.add(name.casefold())
        path=notices/name
        if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_NOTICE or digest(path)!=row["sha256"]:
            raise ValueError("Upstream notice bytes differ: "+name)
    found=inventory(notices)
    if set(x.casefold() for x in found)!=seen:
        raise ValueError("Unexpected or missing notice files")
    if not {"cpython","pillow","pyinstaller"}<=set(r["component"].casefold() for r in rows):
        raise ValueError("Core upstream notice coverage missing")
    return {"scope":"EXACT_NOTICES_PACKAGED_NOT_REDISTRIBUTION_CLEARANCE","source_manifest_sha256":digest(source),
            "distribution_report_sha256":digest(report_dir/REPORTS[0]),
            "notice_count":len(rows),"native_summary":summary}

def verify_packaged(root,manifest=None):
    root=Path(root)
    manifest=verify(root) if manifest is None else manifest
    folder=root/FOLDER
    source=folder/SOURCE_MANIFEST
    receipt=validate_evidence(source,folder,folder/"notices")
    original=read_json(source)["files"]
    final=manifest["files"]
    product={k:v for k,v in final.items() if not k.startswith(FOLDER+"/")}
    if product!=original:
        raise ValueError("Adding notices changed product payload")
    require={FOLDER+"/"+name for name in (*REPORTS,SOURCE_MANIFEST)}
    paths=set(final)-set(product)
    expected=require|{FOLDER+"/notices/"+p for p in inventory(folder/"notices")}
    if paths!=expected:
        raise ValueError("Packaged notice inventory inconsistent")
    # Installed caller may also contain installer-owned legal/uninstall files.
    # The exact installed-tree gate independently checks those; here require
    # every evidence byte matches the final native manifest.
    for path in expected:
        r=final[path];file=root/path
        if file.is_symlink() or file.stat().st_size!=r["bytes"] or digest(file)!=r["sha256"]:
            raise ValueError("Packaged evidence differs: "+path)
    return receipt

def attach(raw,evidence,out):
    raw,evidence,out=map(Path,(raw,evidence,out))
    original=verify(raw)
    if out.exists() or out.resolve().is_relative_to(raw.resolve()) or out.resolve().is_relative_to(evidence.resolve()):
        raise ValueError("Notice output must be a new independent directory")
    if any(p.startswith(FOLDER+"/") for p in original["files"]) or (raw/FOLDER).exists():
        raise ValueError("Source already contains third-party notice namespace")
    validate_evidence(raw/MANIFEST,evidence,evidence/"notices")
    shutil.copytree(raw,out)
    folder=out/FOLDER;folder.mkdir()
    shutil.copyfile(raw/MANIFEST,folder/SOURCE_MANIFEST)
    for name in REPORTS:shutil.copyfile(evidence/name,folder/name)
    shutil.copytree(evidence/"notices",folder/"notices")
    final={**original,"files":inventory(out)}
    (out/MANIFEST).write_text(json.dumps(final,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    if verify(raw)!=original:raise ValueError("Source bundle changed while adding notices")
    receipt=verify_packaged(out)
    print("NATIVE_NOTICES_PACKAGED",receipt["notice_count"],receipt["source_manifest_sha256"],flush=True)
    return receipt

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--raw",type=Path,required=True)
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    attach(a.raw,a.evidence,a.out)

if __name__=="__main__":main()
