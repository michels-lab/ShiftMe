"""Cross-check real bundle provenance before any Setup is compiled.

This verifies evidence integrity, not permission to redistribute.
Unknown obligations stay visible; no legal clearance is inferred.
"""
import json
from pathlib import Path
from tools.installed_inventory import scan, safe_rel, manifest_map, sha
from tools.notice_coverage import normalize, collect_candidates, component_name

PREFIX="third-party-notices/"
CONTROL={"inventory.json","native-provenance.json","embedded-payload.json","README.txt"}
NATIVE={".dll",".pyd",".exe"}


def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate evidence key: "+key)
        result[key]=value
    return result


def load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>16*1024*1024:
        raise ValueError("Missing or oversized distribution evidence")
    return json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique)


def require(condition,message):
    if not condition:
        raise ValueError("Distribution evidence: "+message)


def verify(bundle,manifest=None):
    bundle=Path(bundle)
    actual=manifest_map(scan(bundle) if manifest is None else manifest)
    def file(name):
        safe_rel(name)
        item=actual.get(name.casefold())
        require(item is not None and item["path"]==name,"missing "+name)
        return item
    def evidence(name):
        path=PREFIX+name
        item=file(path)
        data=load(bundle/path)
        require(sha(bundle/path)==item["sha256"],"changed "+path)
        return data
    info=evidence("inventory.json")
    native=evidence("native-provenance.json")
    embedded=evidence("embedded-payload.json")
    require(info["status"]=="NOTICE_COLLECTION_ONLY_RELEASE_REVIEW_REQUIRED","unexpected legal status")
    require(native["schema"]=="shiftme-native-provenance-v1" and native["status"]=="REVIEW_REQUIRED_NOT_LICENSE_CLEARANCE","native schema")
    require(embedded["schema"]=="shiftme-embedded-payload-v1" and embedded["status"]=="REVIEW_REQUIRED","embedded schema")
    require(info["native_provenance"]=="native-provenance.json" and info["embedded_payload"]=="embedded-payload.json","unexpected evidence path")
    require(info["native_summary"]==native["summary"] and info["embedded_summary"]==embedded["classification_counts"],"summary mismatch")
    require(embedded["exe_sha256"]==file("ShiftMe.exe")["sha256"] and embedded["base_library_sha256"]==file("_internal/base_library.zip")["sha256"],"embedded payload mismatch")
    binary={x["path"]:x for x in actual.values() if Path(x["path"]).suffix.casefold() in NATIVE}
    found={}
    gaps=[]
    for item in native["binaries"]:
        name=safe_rel(item["path"])
        require(name in binary and name not in found,"unknown or duplicate native path")
        expected=binary[name]
        require(item["sha256"]==expected["sha256"] and item["bytes"]==expected["bytes"],"native bytes mismatch: "+name)
        found[name]=item["sha256"]
        sources=item["exact_sources"]
        status=item["source_status"]
        require(bool(sources)==(status=="EXACT_SOURCE_BYTES"),"native source status mismatch")
        require(all(s["sha256"]==expected["sha256"] and s["bytes"]==expected["bytes"] for s in sources),"source byte mismatch")
        if status!="EXACT_SOURCE_BYTES":
            gaps.append({"kind":"native-provenance","path":name,"status":status})
        for dep in item["pe_imports"]:
            if dep["resolution"] in ("UNRESOLVED_IMPORT","AMBIGUOUS_BUNDLED_NAMES"):
                gaps.append({"kind":"native-import","path":name,"dependency":dep["name"],"status":dep["resolution"]})
    require(set(found)==set(binary),"native inventory incomplete")
    listed=info["binary_inventory"]
    require(len(listed)==len(found) and {x["path"]:x["sha256"] for x in listed}==found,"binary inventory differs")
    summary={"native_files":len(found),"exact_source_bytes":sum(x["source_status"]=="EXACT_SOURCE_BYTES" for x in native["binaries"]),
             "unresolved_imports":sum(d["resolution"]=="UNRESOLVED_IMPORT" for x in native["binaries"] for d in x["pe_imports"]),
             "ambiguous_imports":sum(d["resolution"]=="AMBIGUOUS_BUNDLED_NAMES" for x in native["binaries"] for d in x["pe_imports"])}
    require(summary==native["summary"],"native counts differ")
    from collections import Counter
    counts=dict(Counter(x["classification"] for x in embedded["pyz_modules"]+embedded["base_library_entries"]))
    require(counts==embedded["classification_counts"],"embedded counts differ")
    notices={}
    for item in info["notices"]:
        name=safe_rel(item["file"])
        require(name.startswith(item["component"]+"/") and name not in notices,"duplicate or invalid notice")
        bound=file(PREFIX+name)
        require(bound["sha256"]==item["sha256"] and bound["bytes"]>0,"notice digest mismatch")
        notices[name]=item["component"]
    expected_notices={x["path"][len(PREFIX):] for x in actual.values() if x["path"].startswith(PREFIX)}
    require(expected_notices==set(notices)|CONTROL,"unlisted or missing legal file")
    require("CPython/LICENSE.txt" in notices,"missing CPython notice")
    require(any(x=="Tcl-Tk" for x in notices.values()),"missing Tcl/Tk notices")
    candidates={component_name(x["name"]):x for x in collect_candidates(embedded,native)}
    covered=set()
    for item in info["distribution_notice_coverage"]:
        name=item["name"]
        require(name in candidates and name not in covered,"unexpected distribution")
        expected=candidates[name]
        require(normalize(item["distribution_name"])==normalize(expected["name"]) and item["version"]==expected["version"] and item["evidence"]==expected["evidence"],"distribution identity mismatch")
        files=item["notice_files"]
        require(len(files)==len(set(files)) and set(files)=={p for p,c in notices.items() if c==name},"distribution notice mismatch")
        missing=item["missing_records"]
        status="collected" if files and not missing else "partial" if files else "missing"
        require(item["status"]==status,"distribution coverage state mismatch")
        if name in ("Pillow","pyinstaller"):
            require(status=="collected","required notice coverage missing")
        if status!="collected":
            gaps.append({"kind":"distribution-notice","component":name,"status":status})
        covered.add(name)
    require(covered==set(candidates),"distribution coverage incomplete")
    return {"schema":"shiftme-distribution-integrity-v1","status":"VERIFIED_EVIDENCE_ONLY_NOT_REDISTRIBUTION_CLEARANCE",
            "notice_count":len(notices),"native_summary":summary,"embedded_summary":counts,
            "inventory_sha256":file(PREFIX+"inventory.json")["sha256"],
            "native_provenance_sha256":file(PREFIX+"native-provenance.json")["sha256"],
            "embedded_payload_sha256":file(PREFIX+"embedded-payload.json")["sha256"],
            "review_items":gaps,"remaining_review":info["remaining_review"]}
