"""Collect actual build-environment legal notices; do not certify distribution compliance."""
import argparse
import hashlib
import importlib.metadata as md
import io
import json
import os
from pathlib import Path
import platform
import sys
import tkinter
from PIL import features
from tools.native_dependency_inventory import inventory,environment_sources
from tools.package_payload_inventory import inventory as payload_inventory

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--bundle",type=Path,required=True)
    args=parser.parse_args()
    bundle=args.bundle.resolve(strict=True)
    if not (bundle/"ShiftMe.exe").is_file():
        raise ValueError("Expected built Windows bundle")
    dest=bundle/"third-party-notices"
    dest.mkdir(exist_ok=False)
    notices=[]
    def save(component,source,filename):
        raw=source.read_bytes()
        if not raw.strip():
            raise ValueError("Empty upstream notice")
        target=dest/component/filename
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(raw)
        notices.append({"component":component,"file":target.relative_to(dest).as_posix(),
                        "sha256":hashlib.sha256(raw).hexdigest()})
    python_root=Path(sys.base_prefix)
    source=next((x for x in (python_root/"LICENSE.txt",python_root/"LICENSE",python_root/"license.txt") if x.is_file()),None)
    if source is None:
        raise ValueError("CPython distribution notice unavailable")
    save("CPython",source,"LICENSE.txt")
    for name in ("Pillow","pyinstaller"):
        dist=md.distribution(name)
        found=[]
        for rel in dist.files or []:
            parts=[x.lower() for x in rel.parts]
            if not any(x.endswith(".dist-info") for x in parts):
                continue
            if "licenses" not in parts and not rel.name.lower().startswith(("license","copying","notice")):
                continue
            source=Path(dist.locate_file(rel))
            if source.is_file():
                found.append((source,rel))
        if not found:
            raise ValueError("Upstream notices unavailable: "+name)
        for n,(source,rel) in enumerate(found,1):
            save(name,source,f"{n:03d}-{rel.name}")
    for file in sorted((python_root/"tcl").rglob("license.terms")):
        if file.is_file():
            save("Tcl-Tk",file,file.parent.name+"-license.terms")
    # CPython's license may contain additional bundled notices. Record actual inventory
    # for independent native dependency/redistribution review; do not infer clearance.
    binary=[]
    for path in sorted(bundle.rglob("*")):
        if path.is_file() and path.suffix.lower() in {".dll",".pyd",".exe"}:
            binary.append({"path":path.relative_to(bundle).as_posix(),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
    native=inventory(bundle,environment_sources(python_root),system_root=Path(os.environ["SystemRoot"])/"System32" if os.name=="nt" else None)
    if {x["path"]:x["sha256"] for x in native["binaries"]}!={x["path"]:x["sha256"] for x in binary}:
        raise ValueError("Native inventory differs from exact bundled binary hashes")
    (dest/"native-provenance.json").write_text(json.dumps(native,indent=2)+"\n",encoding="utf-8")
    if json.loads((dest/"native-provenance.json").read_text(encoding="utf-8"))!=native:
        raise ValueError("Native provenance serialization mismatch")
    embedded=payload_inventory(bundle)
    (dest/"embedded-payload.json").write_text(json.dumps(embedded,indent=2)+"\n",encoding="utf-8")
    if json.loads((dest/"embedded-payload.json").read_text(encoding="utf-8"))!=embedded:
        raise ValueError("Embedded payload serialization mismatch")
    print("EMBEDDED_PAYLOAD_INVENTORY",len(embedded["pyz_modules"]),len(embedded["base_library_entries"]),embedded["classification_counts"],flush=True)
    detail=io.StringIO()
    features.pilinfo(out=detail)
    data={"status":"NOTICE_COLLECTION_ONLY_RELEASE_REVIEW_REQUIRED","python":platform.python_version(),
          "pillow":md.version("Pillow"),"pyinstaller":md.version("pyinstaller"),
          "tcl":tkinter.Tcl().eval("info patchlevel"),"tk":tkinter.TkVersion,
          "notices":notices,"binary_inventory":binary,"native_provenance":"native-provenance.json","native_summary":native["summary"],"embedded_payload":"embedded-payload.json","embedded_summary":embedded["classification_counts"],"pillow_features":detail.getvalue(),
          "remaining_review":["Map all bundled native libraries and static wheel dependencies to exact upstream obligations.",
                              "Confirm Tcl/Tk, Microsoft runtime and installer redistribution requirements.",
                              "Confirm source offers/attributions if applicable. No release approval inferred."]}
    (dest/"inventory.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    (dest/"README.txt").write_text("Third-party upstream notices collected from the actual build environment. See inventory.json. Third-party licenses retain their own terms. This inventory is not final distribution clearance.\n",encoding="utf-8")
    print("THIRD_PARTY_NOTICE_COLLECTION",len(notices),len(binary),native["summary"])

if __name__=="__main__":
    main()
