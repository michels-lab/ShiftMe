"""Stage and verify a non-release Windows native host/engine bundle.

This is the common payload shape for later Setup integration. Never overwrite
an existing directory, publish a release, or infer redistribution clearance.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

MANIFEST="webview-bundle.json"

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def inventory(root):
    root=Path(root)
    rows={}
    folded=set()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Bundle links are not admitted")
        if not path.is_file():
            if not path.is_dir():raise ValueError("Unexpected bundle entry")
            continue
        rel=path.relative_to(root).as_posix()
        if rel.casefold() in folded:raise ValueError("Case-colliding bundle paths")
        folded.add(rel.casefold())
        if rel==MANIFEST:continue
        rows[rel]={"bytes":path.stat().st_size,"sha256":digest(path)}
    return rows

def verify(root):
    root=Path(root)
    if not root.is_dir() or root.is_symlink():raise ValueError("Invalid bundle directory")
    path=root/MANIFEST
    if path.is_symlink() or path.stat().st_size>16*1024*1024:
        raise ValueError("Invalid bundle manifest")
    data=json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema")!=1 or data.get("scope")!="internal-native-candidate":
        raise ValueError("Invalid bundle contract")
    files=inventory(root)
    if files!=data.get("files"):raise ValueError("Bundle inventory mismatch")
    required={"ShiftMe.exe","ShiftMeWebView.dll","ShiftMeWebView.runtimeconfig.json",
              "frontend/index.html","frontend/app.js","engine/ShiftMeEngine.exe"}
    if not required<=files.keys() or "ShiftMeWebView.exe" in files:
        raise ValueError("Incomplete or duplicate native entrypoint")
    if any(Path(p).name.lower() in ("_tkinter.pyd","tcl86t.dll","tk86t.dll") or
           {"_tcl_data","_tk_data"}&set(Path(p).parts) for p in files):
        raise ValueError("Unexpected Tk runtime")
    return data

def stage(host,engine,out):
    host,engine,out=map(Path,(host,engine,out))
    if any(p.is_symlink() for p in (host,engine,out)):
        raise ValueError("Bundle roots may not be links")
    if out.exists():raise FileExistsError(out)
    # Validate input trees before copying, including links and path collisions.
    inventory(host);inventory(engine)
    if not (host/"ShiftMeWebView.exe").is_file() or not (engine/"ShiftMeEngine.exe").is_file():
        raise ValueError("Missing native host or standalone engine")
    if (host/"engine").exists() or (host/"ShiftMe.exe").exists() or (host/MANIFEST).exists():
        raise ValueError("Host publication is not clean")
    if any(out.resolve().is_relative_to(p.resolve()) for p in (host,engine)):
        raise ValueError("Bundle destination overlaps input")
    shutil.copytree(host,out)
    (out/"ShiftMeWebView.exe").rename(out/"ShiftMe.exe")
    shutil.copytree(engine,out/"engine")
    data={"schema":1,"scope":"internal-native-candidate","files":inventory(out)}
    (out/MANIFEST).write_text(json.dumps(data,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return verify(out)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--host",type=Path)
    parser.add_argument("--engine",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    if args.verify:
        if args.host or args.engine:parser.error("Verify takes only --out")
        data=verify(args.out)
    else:
        if args.host is None or args.engine is None:parser.error("Stage requires host and engine")
        data=stage(args.host,args.engine,args.out)
    print("WEBVIEW_BUNDLE_VERIFIED",len(data["files"]),flush=True)

if __name__=="__main__":main()
