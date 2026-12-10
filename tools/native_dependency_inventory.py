"""Read-only build provenance, not redistribution/legal clearance.

Inventory each PE file and the direct/delay import graph. Exact bytes may
match a build-environment source; same-name candidates are NOT proof.
Static/embedded dependencies and redistribution terms remain human review.
"""
from collections import defaultdict
import hashlib
import importlib.metadata as md
import os
from pathlib import Path
import re
import sys

NATIVE={".dll",".pyd",".exe"}
NAME=re.compile(r"[a-z0-9_+.\-]{1,200}\Z",re.ASCII)

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as handle:
        while block:=handle.read(1024*1024):
            h.update(block)
    return h.hexdigest()

def native_files(root):
    root=Path(root)
    if not root.is_dir():
        return []
    return sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.casefold() in NATIVE)

def environment_sources(python_root=None):
    root=Path(python_root or sys.base_prefix)
    source=[]
    # A name/version + relative distribution record, never a personal path.
    for name in ("Pillow","PyInstaller","pyinstaller-hooks-contrib"):
        dist=md.distribution(name)
        for rel in dist.files or ():
            if rel.suffix.casefold() not in NATIVE:
                continue
            path=Path(dist.locate_file(rel))
            if path.is_file():
                source.append((name+" "+dist.version,str(rel).replace("\\","/"),path))
    for folder in (root/"DLLs",root/"tcl"):
        for path in native_files(folder):
            source.append(("CPython "+sys.version.split()[0],path.relative_to(root).as_posix(),path))
    for path in sorted(root.glob("*")):
        if path.is_file() and path.suffix.casefold() in NATIVE:
            source.append(("CPython "+sys.version.split()[0],path.name,path))
    return source

def source_index(sources):
    by_name=defaultdict(list)
    for component,relative,path in sources:
        path=Path(path)
        if not path.is_file() or path.is_symlink():
            continue
        by_name[path.name.casefold()].append({"component":component,"record":relative,
            "sha256":sha(path),"bytes":path.stat().st_size})
    return by_name

def imports(path):
    import pefile
    pe=pefile.PE(str(path),fast_load=True)
    try:
        pe.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
        found=set()
        for field,kind in (("DIRECTORY_ENTRY_IMPORT","direct"),("DIRECTORY_ENTRY_DELAY_IMPORT","delay")):
            for entry in getattr(pe,field,()):
                name=entry.dll.decode("ascii").casefold()
                if not NAME.fullmatch(name):
                    raise ValueError("Unsafe or malformed PE import name")
                found.add((name,kind))
        return sorted(found)
    finally:
        pe.close()

def classify_import(name,bundled,system_root=None):
    if not NAME.fullmatch(name):
        raise ValueError("Malformed dependency name")
    candidates=bundled.get(name,[])
    if len(candidates)==1:
        return {"resolution":"BUNDLED_NAME_MATCH","bundle_candidates":candidates}
    if len(candidates)>1:
        return {"resolution":"AMBIGUOUS_BUNDLED_NAMES","bundle_candidates":candidates}
    if name.startswith(("api-ms-win-","ext-ms-")):
        return {"resolution":"WINDOWS_API_SET_NOT_BUNDLED"}
    if system_root is not None and (Path(system_root)/name).is_file():
        return {"resolution":"SYSTEM32_PRESENT_NOT_BUNDLED"}
    return {"resolution":"UNRESOLVED_IMPORT"}

def inventory(bundle,sources,*,parse=imports,system_root=None):
    root=Path(bundle)
    files=native_files(root)
    if not files:
        raise ValueError("No bundled native files")
    by_name=defaultdict(list)
    for path in files:
        if path.is_symlink():
            raise ValueError("Native symlinks not supported")
        by_name[path.name.casefold()].append(path.relative_to(root).as_posix())
    index=source_index(sources)
    binaries=[]
    for path in files:
        digest=sha(path)
        size=path.stat().st_size
        candidates=index.get(path.name.casefold(),[])
        exact=[x for x in candidates if x["sha256"]==digest and x["bytes"]==size]
        status=("EXACT_SOURCE_BYTES" if exact else "SAME_NAME_UNVERIFIED" if candidates else
                "PRODUCT_EXECUTABLE_REQUIRES_BUILD_PROVENANCE" if path.relative_to(root).as_posix()=="ShiftMe.exe" else
                "NO_MATCHING_SOURCE_RECORD")
        deps=[{"name":name,"kind":kind,**classify_import(name,by_name,system_root)}
              for name,kind in parse(path)]
        binaries.append({"path":path.relative_to(root).as_posix(),"bytes":size,"sha256":digest,
            "source_status":status,"exact_sources":exact,"unverified_same_name_sources":[x for x in candidates if x not in exact],
            "pe_imports":deps})
    return {"schema":"shiftme-native-provenance-v1","status":"REVIEW_REQUIRED_NOT_LICENSE_CLEARANCE",
            "summary":{"native_files":len(binaries),"exact_source_bytes":sum(x["source_status"]=="EXACT_SOURCE_BYTES" for x in binaries),
                       "unresolved_imports":sum(d["resolution"]=="UNRESOLVED_IMPORT" for x in binaries for d in x["pe_imports"]),
                       "ambiguous_imports":sum(d["resolution"]=="AMBIGUOUS_BUNDLED_NAMES" for x in binaries for d in x["pe_imports"])},
            "binaries":binaries,"limitations":["PE import names do not prove runtime resolution or legal rights.",
            "Static/embedded dependencies, dynamically loaded modules, build transformations and upstream redistribution obligations require separate review."]}
