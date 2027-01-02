"""Create a narrowly scoped, source-bound legacy quarantine list for internal Setup.

No wildcards, deletion commands or caller-provided arbitrary paths.
The published v0.2.5 receipt must be separately bound before release use.
"""
import json
from pathlib import Path
from tools.installed_inventory import manifest_map,STATIC,INNO,sha
from tools.published_baseline import load_receipt,SCHEMA

BASELINE="33a2ee9a042b1e13b772e30258ec7aac182448da"

def obsolete(old,new):
    if old.get("schema") not in ("shiftme-setup-build-v1",SCHEMA) or old.get("source_commit")!=BASELINE or old.get("version")!="0.2.5":
        raise ValueError("Exact stable v0.2.5 receipt required")
    previous=manifest_map(old["bundle"])
    current=manifest_map(new)
    protected={p.casefold() for p in STATIC|INNO|{"ShiftMe.exe"}}
    result=[]
    for key,row in sorted(previous.items()):
        if key in current or key in protected:continue
        name=row["path"]
        if not (name.startswith("_internal/") or name.startswith("third-party-notices/")):
            raise ValueError("Unexpected historical payload namespace: "+name)
        # Compiler input is plain ASCII, one path and digest per line.
        if not name.isascii():raise ValueError("Non-ASCII historical path requires review")
        result.append(row)
    if not result:raise ValueError("Empty historical retirement list")
    return result

def retirement_variants(rebuilt,published,manifest):
    rows=obsolete(rebuilt,manifest)
    official=obsolete(published,manifest) if published is not None else rows
    first=manifest_map(rows); second=manifest_map(official)
    if set(first)!=set(second):
        raise ValueError("Historical retirement path sets differ")
    result=[]
    for key,row in sorted(first.items()):
        if row["path"]!=second[key]["path"]:
            raise ValueError("Historical retirement path spelling differs")
        hashes=sorted({row["sha256"],second[key]["sha256"]})
        result.append((row["path"],hashes))
    return result

def write_list(receipt,manifest,dest,*,published_receipt=None,published_directory=None):
    receipt=Path(receipt).resolve(strict=True)
    old=json.loads(receipt.read_text(encoding="utf-8"))
    if old.get("schema")!="shiftme-setup-build-v1" or sha(receipt.parent/"ShiftMe-Setup.exe")!=old["setup_sha256"]:
        raise ValueError("Historical Setup digest differs")
    official=None; binding=None
    if published_receipt is not None or published_directory is not None:
        if published_receipt is None or published_directory is None:
            raise ValueError("Published receipt and asset directory required together")
        _,official=load_receipt(published_receipt,receipt,published_directory)
        binding={"setup_sha256":official["setup_sha256"],"receipt_sha256":sha(published_receipt)}
    rows=retirement_variants(old,official,manifest)
    with Path(dest).open("x",encoding="ascii",newline="\n") as stream:
        for path,hashes in rows:stream.write(path.replace("/","\\")+"|"+"|".join(hashes)+"\n")
    return {"source":BASELINE,"setup_sha256":old["setup_sha256"],"receipt_sha256":sha(receipt),
            "list_sha256":sha(dest),"count":len(rows),"published":binding,
            "scope":"source rebuild and independently verified published asset" if binding else "reconstructed baseline, not published asset"}
