"""Source-bound, exact installed tree audit; no cleanup or mutation."""
import hashlib
import os
from pathlib import Path,PurePosixPath
import re

MAX_FILES=20000
HASH=re.compile(r"[0-9a-f]{64}\Z")
DEVICES={"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}
STATIC={"LICENSE.txt","LICENSE.es.txt","LICENSE.en.txt"}
LEGACY_GUIDE="TaskbarPinning.txt"
# Inno owns these generated lifecycle files, which cannot be byte-bound
# to the payload before the installation. No wildcard executable allowance.
INNO={"unins000.exe","unins000.dat","unins000.msg"}

def safe_rel(value):
    if not isinstance(value,str) or not value or len(value)>1024 or "\\" in value or ":" in value or value.startswith("/"):
        raise ValueError("Invalid relative installation path")
    parts=value.split("/")
    if any(not p or p in (".","..") or p.endswith((" ",".")) or p.split(".")[0].upper() in DEVICES
           or any(ord(c)<32 or c in '<>"|?*' for c in p) for p in parts):
        raise ValueError("Unsafe Windows installation path")
    return value

def safe_node(path):
    if path.is_symlink() or (hasattr(path,"is_junction") and path.is_junction()):
        raise ValueError("Link or junction in installation tree")
    return path

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk:=stream.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def row(path,name):
    safe_rel(name)
    safe_node(path)
    if not path.is_file():
        raise ValueError("Expected ordinary installation file")
    return {"path":name,"bytes":path.stat().st_size,"sha256":sha(path)}

def scan(root):
    root=safe_node(Path(root))
    if not root.is_dir():
        raise ValueError("Missing installation directory")
    entries=[]
    seen=set()
    for folder,dirs,files in os.walk(root,followlinks=False):
        folder=Path(folder)
        for name in [*dirs,*files]:
            p=safe_node(folder/name)
            rel=safe_rel(p.relative_to(root).as_posix())
            key=rel.casefold()
            if key in seen:
                raise ValueError("Case-colliding Windows installation paths")
            seen.add(key)
            if len(seen)>MAX_FILES:
                raise ValueError("Installation inventory exceeds entry limit")
        for name in files:
            p=folder/name
            entries.append(row(p,p.relative_to(root).as_posix()))
    return sorted(entries,key=lambda x:x["path"])

def manifest_map(rows):
    if not isinstance(rows,list) or not rows or len(rows)>MAX_FILES:
        raise ValueError("Invalid installation manifest count")
    result={}
    for item in rows:
        if not isinstance(item,dict) or set(item)!={"path","bytes","sha256"}:
            raise ValueError("Malformed installation manifest row")
        name=safe_rel(item["path"])
        if name.casefold() in result or type(item["bytes"]) is not int or item["bytes"]<0 or not isinstance(item["sha256"],str) or not HASH.fullmatch(item["sha256"]):
            raise ValueError("Duplicate or invalid installation manifest row")
        result[name.casefold()]=item
    return result

def verify_installed(root,bundle,static=None,*,historical=False,legacy_guide=None):
    expected=manifest_map(bundle)
    if set(expected)&{x.casefold() for x in STATIC|INNO|{LEGACY_GUIDE}}:
        raise ValueError("Bundle collides with installer-owned file")
    if static is not None:
        extra=manifest_map(static)
        if set(extra)!={x.casefold() for x in (STATIC|({LEGACY_GUIDE} if historical else set()))}:
            raise ValueError("Incomplete source-bound installer static files")
        expected.update(extra)
    if legacy_guide is not None:
        # On in-place upgrades only: retain the preverified obsolete app-owned
        # guide if Inno leaves it behind; never delete or bless unrelated files.
        legacy=manifest_map([legacy_guide])
        if historical or set(legacy)!={LEGACY_GUIDE.casefold()}:
            raise ValueError("Invalid historical guide receipt")
    else:
        legacy={}
    actual=manifest_map(scan(root))
    if legacy and LEGACY_GUIDE.casefold() in actual:
        expected.update(legacy)
    for key,item in expected.items():
        if actual.get(key)!=item:
            raise RuntimeError("Installed content mismatch: "+item["path"])
    allowed={x.casefold() for x in INNO}|({x.casefold() for x in STATIC|({LEGACY_GUIDE} if historical else set())} if static is None else set())
    unexpected=set(actual)-set(expected)-allowed
    if unexpected:
        raise RuntimeError("Unexpected installed files: "+", ".join(sorted(actual[key]["path"] for key in unexpected)[:10]))
    if not {"unins000.exe","unins000.dat"}<=set(actual):
        raise RuntimeError("Missing installer lifecycle files")
    return {"expected_verified":len(expected),"actual_files":len(actual),
            "installer_generated":sorted(actual[key]["path"] for key in actual if key in {x.casefold() for x in INNO}),
            "legacy_static_unbound":static is None,"unexpected":0}
