"""Enumerate the actual embedded Python payload and static feature evidence.
This is an inventory for independent redistribution review, not legal clearance.
Read only the locally built PyInstaller executable; never inspect arbitrary downloads.
"""
from collections import Counter
import hashlib
import importlib.metadata as md
from pathlib import Path,PurePosixPath
import re
import sys
import zipfile

MAX_ENTRIES=20000
MAX_ARCHIVE=250*1024*1024
MODULE=re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\Z")
SAFE_NAME=re.compile(r"[A-Za-z0-9_./+\-]{1,512}\Z")

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk:=stream.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def safe_entry(name):
    if not isinstance(name,str) or not SAFE_NAME.fullmatch(name) or name.startswith("/") or ".." in PurePosixPath(name).parts:
        raise ValueError("Unexpected archive entry name (not disclosed)")
    return name

def owner(name,packages,stdlib):
    if not MODULE.fullmatch(name):
        return {"classification":"unclassified","candidates":[]}
    first=name.split(".")[0]
    if first=="shiftme":
        return {"classification":"product","candidates":["ShiftMe"]}
    if first in stdlib:
        return {"classification":"stdlib","candidates":["CPython"]}
    if first in ("pyimod01_archive","pyimod02_importers","pyimod03_ctypes","pyimod04_pywin32","pyiboot01_bootstrap") or first.startswith("pyi_rth_"):
        return {"classification":"bootloader-runtime","candidates":["PyInstaller"]}
    matches=sorted(set(packages.get(first,[])))
    return {"classification":"distribution-candidate" if matches else "unclassified","candidates":matches}

def modules(rows,packages,stdlib):
    if len(rows)>MAX_ENTRIES:
        raise ValueError("Embedded module count exceeds limit")
    return [{"name":safe_entry(name),**owner(name,packages,stdlib)} for name in sorted(rows)]

def zip_modules(path,packages,stdlib):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_ARCHIVE:
        raise ValueError("Missing or oversized base-library archive")
    with zipfile.ZipFile(path) as z:
        names=[safe_entry(x.filename) for x in z.infolist() if not x.is_dir()]
        if len(names)>MAX_ENTRIES or len(set(names))!=len(names):
            raise ValueError("Invalid base library inventory")
        result=[]
        for name in sorted(names):
            module=name.removesuffix(".pyc").replace("/",".").removesuffix(".__init__")
            result.append({"entry":name,"module":module,**owner(module,packages,stdlib)})
        return result

def embedded(exe,packages,stdlib):
    from PyInstaller.archive.readers import CArchiveReader
    if exe.is_symlink() or not exe.is_file() or exe.stat().st_size>MAX_ARCHIVE:
        raise ValueError("Expected bounded local PyInstaller executable")
    archive=CArchiveReader(str(exe))
    if not 1<=len(archive.toc)<=MAX_ENTRIES:
        raise ValueError("Invalid embedded CArchive inventory")
    entries=[]; python=[]
    for name,info in sorted(archive.toc.items()):
        name=safe_entry(name.replace("\\","/"))
        kind=info[-1]
        if isinstance(kind,bytes): kind=kind.decode("ascii")
        entries.append({"name":name,"type":kind})
        if kind=="z":
            pyz=archive.open_embedded_archive(name)
            python.extend(modules(pyz.toc,packages,stdlib))
    if not python or not any(x["name"]=="shiftme.core" for x in python):
        raise ValueError("Missing exact ShiftMe embedded module inventory")
    return entries,python

def notice_records(dist):
    """The same upstream record selection drives inventory and collection."""
    result=[]
    for rel in dist.files or ():
        parts=[x.casefold() for x in rel.parts]
        if not any(x.endswith(".dist-info") for x in parts):
            continue
        if "licenses" not in parts and not rel.name.casefold().startswith(("license","copying","notice","copyright","authors")):
            continue
        safe_entry(str(rel).replace("\\","/"))
        result.append(rel)
    return sorted(result,key=lambda x:str(x).replace("\\","/").casefold())

def distribution_metadata(name):
    d=md.distribution(name)
    metadata=d.metadata
    # No environment filesystem paths, tokens, or raw metadata copied.
    expression=metadata.get("License-Expression")
    return {"name":metadata.get("Name") or name,"version":d.version,
        "license_expression":expression if expression and len(expression)<=512 else None,
        "license_classifiers":sorted(x for x in metadata.get_all("Classifier",[]) if x.startswith("License ::")),
        "notice_records":[str(x).replace("\\","/") for x in notice_records(d)]}

def inventory(bundle,*,exe_name="ShiftMe.exe"):
    from PIL import features
    bundle=Path(bundle)
    if exe_name not in ("ShiftMe.exe","ShiftMeEngine.exe"):raise ValueError("Unexpected package entrypoint")
    exe=bundle/exe_name
    packages=md.packages_distributions()
    stdlib=sys.stdlib_module_names
    before=sha(exe)
    entries,python=embedded(exe,packages,stdlib)
    base=bundle/"_internal"/"base_library.zip"
    base_digest=sha(base)
    base_rows=zip_modules(base,packages,stdlib)
    if sha(exe)!=before or sha(base)!=base_digest:
        raise ValueError("Packaged payload changed during inventory")
    counts=Counter(x["classification"] for x in python+base_rows)
    candidates=sorted({name for x in python+base_rows for name in x["candidates"] if name not in {"CPython","ShiftMe","PyInstaller"}}|{"Pillow","PyInstaller"})
    dists=[distribution_metadata(name) for name in candidates]
    pil=[{"feature":name,"version":features.version(name)} for name in sorted(features.get_supported())]
    return {"schema":"shiftme-embedded-payload-v1","status":"REVIEW_REQUIRED",
        "exe_sha256":before,"base_library_sha256":base_digest,"carchive_entries":entries,
        "pyz_modules":python,"base_library_entries":base_rows,"classification_counts":dict(counts),
        "distribution_candidates":dists,"pillow_supported_features":pil,
        "limitations":["Module names and wheel metadata are provenance candidates, not license clearance.",
            "Static codec libraries, modified bootloader, native system runtime and installer obligations require independent review."]}
