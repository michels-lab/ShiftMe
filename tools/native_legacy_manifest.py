"""Create a narrowly scoped, source-bound legacy quarantine list for internal Setup.

No wildcards, deletion commands or caller-provided arbitrary paths.
The published v0.2.5 receipt must be separately bound before release use.
"""
import json
from pathlib import Path
from tools.installed_inventory import manifest_map,STATIC,INNO,sha

BASELINE="33a2ee9a042b1e13b772e30258ec7aac182448da"

def obsolete(old,new):
    if old.get("schema")!="shiftme-setup-build-v1" or old.get("source_commit")!=BASELINE or old.get("version")!="0.2.5":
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

def write_list(receipt,manifest,dest):
    receipt=Path(receipt).resolve(strict=True)
    old=json.loads(receipt.read_text(encoding="utf-8"))
    if sha(receipt.parent/"ShiftMe-Setup.exe")!=old["setup_sha256"]:
        raise ValueError("Historical Setup digest differs")
    rows=obsolete(old,manifest)
    with Path(dest).open("x",encoding="ascii",newline="\n") as stream:
        for row in rows:stream.write(row["path"].replace("/","\\")+"|"+row["sha256"]+"\n")
    return {"source":BASELINE,"setup_sha256":old["setup_sha256"],"receipt_sha256":sha(receipt),
            "list_sha256":sha(dest),"count":len(rows),"scope":"reconstructed baseline, not published asset"}
