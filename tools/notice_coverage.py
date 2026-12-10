"""Collect upstream notice bytes for the distributions actually evidenced in the bundle."""
import hashlib
import importlib.metadata as md
import re
from pathlib import Path
from tools.package_payload_inventory import notice_records

NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}\Z")
MAX_NOTICE=2*1024*1024
MAX_NOTICES=128
REQUIRED={"pillow","pyinstaller"}
# Installed paths are a product compatibility contract, not a display
# spelling from wheel metadata. Preserve the historical directory names.
HISTORICAL_COMPONENTS={"pillow":"Pillow","pyinstaller":"pyinstaller"}

def normalize(name):
    if not isinstance(name,str) or not NAME.fullmatch(name):
        raise ValueError("Unsafe distribution name")
    return re.sub(r"[-_.]+","-",name).casefold()

def component_name(name):
    key=normalize(name)
    return HISTORICAL_COMPONENTS.get(key,key)

def collect_candidates(embedded,native):
    """Union exact native-source distribution matches and embedded candidates.

    The latter are explicitly candidates, not proof of legal obligations.
    Never collect unrelated packages merely because pip installed them.
    """
    selected={}
    def add(name,version,reason):
        key=normalize(name)
        if not isinstance(version,str) or not version or len(version)>100:
            raise ValueError("Missing distribution version")
        row=selected.setdefault(key,{"name":name,"version":version,"evidence":[]})
        if row["version"]!=version:
            raise ValueError("Conflicting build distribution versions")
        if reason not in row["evidence"]:
            row["evidence"].append(reason)
    for row in embedded["distribution_candidates"]:
        add(row["name"],row["version"],"embedded-inventory-candidate")
    for binary in native["binaries"]:
        for source in binary["exact_sources"]:
            name,version=source["component"].rsplit(" ",1)
            if name.casefold()!="cpython":
                add(name,version,"exact-native-source-match")
    if not REQUIRED<=selected.keys():
        raise ValueError("Required build distribution evidence missing")
    return [selected[key] for key in sorted(selected)]

class NoticeCollector:
    def __init__(self,dest):
        self.dest=Path(dest)
        self.notices=[]
        self.seen=set()

    def save(self,component,source,filename):
        if not NAME.fullmatch(component) or not isinstance(filename,str) or not filename or len(filename)>140 or any(x in filename for x in ("/","\\",":")) or filename in (".",".."):
            raise ValueError("Unsafe notice output name")
        source=Path(source)
        if source.is_symlink() or not source.is_file() or source.stat().st_size>MAX_NOTICE:
            raise ValueError("Missing, linked or oversized upstream notice")
        with source.open("rb") as stream:
            raw=stream.read(MAX_NOTICE+1)
        if not raw.strip() or len(raw)>MAX_NOTICE:
            raise ValueError("Empty or oversized upstream notice")
        target=self.dest/component/filename
        rel=target.relative_to(self.dest).as_posix()
        if rel.casefold() in self.seen or len(self.notices)>=MAX_NOTICES:
            raise ValueError("Duplicate or excessive notice files")
        target.parent.mkdir(exist_ok=True)
        with target.open("xb") as out:
            out.write(raw)
        if target.read_bytes()!=raw:
            raise OSError("Notice byte verification failed")
        self.seen.add(rel.casefold())
        row={"component":component,"file":rel,"sha256":hashlib.sha256(raw).hexdigest()}
        self.notices.append(row)
        return row

    def distributions(self,embedded,native,*,distribution=md.distribution):
        coverage=[]
        for candidate in collect_candidates(embedded,native):
            name=candidate["name"]
            component=component_name(name)
            dist=distribution(name)
            if normalize(dist.metadata.get("Name") or name)!=normalize(name) or dist.version!=candidate["version"]:
                raise ValueError("Distribution identity changed during collection")
            rows=[]
            absent=[]
            records=notice_records(dist)
            for index,rel in enumerate(records,1):
                source=Path(dist.locate_file(rel))
                if not source.is_file():
                    absent.append(str(rel).replace("\\","/"))
                    continue
                row=self.save(component,source,f"{index:03d}-{rel.name}")
                rows.append(row["file"])
            status="collected" if rows and not absent else "partial" if rows else "missing"
            if normalize(name) in REQUIRED and status!="collected":
                raise ValueError("Required upstream notices unavailable: "+name)
            coverage.append({**candidate,"distribution_name":name,"name":component,"status":status,"notice_files":rows,
                "missing_records":absent})
        return coverage
