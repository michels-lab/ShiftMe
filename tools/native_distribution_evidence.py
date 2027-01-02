"""Collect native candidate dependency evidence; no redistribution approval.

Reports are outside the installer payload. Exact bundle hashes, Python archive
inventory and NuGet dependency metadata remain linked to the tested candidate.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
from tools.stage_webview_bundle import verify,MANIFEST,digest
from tools.native_dependency_inventory import inventory,environment_sources,native_files
from tools.package_payload_inventory import inventory as embedded_inventory
from tools.notice_coverage import NoticeCollector

KEY=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,160}/[A-Za-z0-9][A-Za-z0-9._+-]{0,80}\Z")

def dotnet_records(bundle,collector):
    path=bundle/"ShiftMeWebView.deps.json"
    if not path.is_file() or path.stat().st_size>16*1024*1024:
        raise ValueError("Missing or oversized .NET dependency manifest")
    data=json.loads(path.read_text(encoding="utf-8"))
    cache=Path(os.environ.get("NUGET_PACKAGES") or Path.home()/".nuget"/"packages")
    records=[];sources=[]
    for key,item in sorted(data["libraries"].items()):
        if not KEY.fullmatch(key):raise ValueError("Unexpected .NET dependency identity")
        name,version=key.split("/")
        package=cache/name.lower()/version.lower()
        row={"name":name,"version":version,"type":item.get("type"),
             "package_sha512":item.get("sha512"),"source_cache_present":package.is_dir(),"notices":[]}
        if package.is_dir():
            for p in native_files(package):
                sources.append((key.replace("/"," "),p.relative_to(package).as_posix(),p))
            for p in sorted(package.iterdir()):
                if p.is_file() and p.name.casefold().startswith(("license","notice","third-party","thirdparty","copying")):
                    component="dotnet-"+name.lower()
                    if len(component)<=80:
                        row["notices"].append(collector.save(component,p,p.name)["file"])
        records.append(row)
    return {"deps_sha256":digest(path),"runtime_target":data["runtimeTarget"]["name"],
            "libraries":records},sources

def collect(bundle,out):
    bundle=Path(bundle).resolve(strict=True);out=Path(out).resolve()
    if out.is_relative_to(bundle):raise ValueError("Evidence must not mutate the bundle")
    before=verify(bundle)
    out.mkdir(parents=True,exist_ok=False)
    notices=out/"notices";notices.mkdir()
    collector=NoticeCollector(notices)
    python_root=Path(sys.base_prefix)
    license_file=next((p for p in (python_root/"LICENSE.txt",python_root/"LICENSE",python_root/"license.txt") if p.is_file()),None)
    if license_file is None:raise ValueError("CPython license missing")
    collector.save("CPython",license_file,"LICENSE.txt")
    system=Path(os.environ["SystemRoot"])/"System32" if os.name=="nt" else None
    python_sources=environment_sources(python_root)
    engine=bundle/"engine"
    python_native=inventory(engine,python_sources,system_root=system)
    embedded=embedded_inventory(engine,exe_name="ShiftMeEngine.exe")
    coverage=collector.distributions(embedded,python_native)
    dotnet,dotnet_sources=dotnet_records(bundle,collector)
    native=inventory(bundle,python_sources+dotnet_sources,system_root=system)
    expected={path:row for path,row in before["files"].items() if Path(path).suffix.casefold() in {".exe",".dll",".pyd"}}
    actual={row["path"]:{"bytes":row["bytes"],"sha256":row["sha256"]} for row in native["binaries"]}
    if actual!=expected or verify(bundle)!=before:
        raise ValueError("Native evidence does not match exact staged payload")
    report={"schema":"shiftme-native-distribution-evidence-v1","status":"REVIEW_REQUIRED_NOT_REDISTRIBUTION_CLEARANCE",
            "bundle_manifest_sha256":digest(bundle/MANIFEST),"dotnet":dotnet,
            "python_notice_coverage":coverage,"notice_files":collector.notices,
            "native_summary":native["summary"],"embedded_summary":embedded["classification_counts"],
            "remaining_review":["NuGet license terms and Microsoft runtime redistribution",
              "WebView2 Evergreen prerequisite and redistribution path",
              "All native and static dependencies including Pillow codecs",
              "Approved publisher signature and art distribution authorization"]}
    for name,value in (("native-distribution.json",report),("native-provenance.json",native),("python-embedded.json",embedded)):
        (out/name).write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")
    print("NATIVE_DISTRIBUTION_EVIDENCE",native["summary"],len(collector.notices),flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--bundle",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    collect(args.bundle,args.out)

if __name__=="__main__":main()
