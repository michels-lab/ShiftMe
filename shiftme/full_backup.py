"""Portable full-library snapshots; bounded, explicit, append-only restoration."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from contextlib import contextmanager
import zipfile
from .core import PHASES, LEGACY_PHASES, phase_set, MAX_IMAGE, Settings, load_settings, _save_settings
from .library import (ID, originals, durable_original_items, create_theme, safe_name, digest, normalize,
                      CapacityError,
                      MAX_THEMES,MAX_TOTAL,MAX_MANIFEST,library_usage,ensure_capacity)
from .locking import exclusive
from .archive_publish import publish_new,new_destination,notify
from .archive_envelope import preflight_zip, open_bounded_zip


def content_identity(settings,rows):
    """Canonical content identity, independent of archive timestamps."""
    canonical={"settings":settings.encode(),"themes":rows}
    return hashlib.sha256(json.dumps(canonical,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def verified_source_identity(root,settings,*,progress=None):
    """Read and decode every original; never trust manifest hashes alone.

    Bounded to one original at a time. Caller either holds settings.lock
    or validates an optimistic profile snapshot before publication. This
    path does not create a temporary archive or mutate the profile.
    """
    ids=_all_ids(root)
    if settings.theme!="horizon" and settings.theme not in ids:
        raise ValueError("Selected theme missing")
    rows=[]
    total=0
    for index,ident in enumerate(ids):
        notify(progress,"Verificando originales locales",index,len(ids))
        name,items=durable_original_items(root,ident)
        hashes={}
        for phase,data in items:
            total+=len(data)
            if total>MAX_TOTAL-MAX_MANIFEST:
                raise ValueError("Library exceeds portable snapshot byte limit")
            hashes[phase]=digest(data)
            del data
        rows.append({"id":ident,"name":name,"sha256":hashes})
    if _all_ids(root)!=ids or load_settings(root)!=settings:
        raise ValueError("Library or settings changed during verification; retry")
    notify(progress,"Originales locales verificados",len(ids),len(ids))
    return content_identity(settings,rows)


def _archive_path(root,dest):
    try:
        return new_destination(root,dest)
    except FileExistsError as exc:
        raise ValueError("Choose a new destination outside ShiftMe data") from exc

def _all_ids(root):
    parent=Path(root)/"themes"
    if parent.is_symlink() or (hasattr(parent,"is_junction") and parent.is_junction()):
        raise ValueError("Unsafe library directory")
    if not parent.exists():
        return []
    items=sorted(p.name for p in parent.iterdir() if ID.fullmatch(p.name))
    if len(items)>MAX_THEMES:
        raise ValueError("Library exceeds portable snapshot limit")
    if any(not (parent/i).is_dir() or (parent/i).is_symlink() or (hasattr(parent/i,"is_junction") and (parent/i).is_junction()) for i in items):
        raise ValueError("Unsafe theme entry")
    return items

def _metadata(z):
    infos=z.infolist()
    names=[i.filename for i in infos]
    if len(names)>1+MAX_THEMES*len(PHASES) or len(names)!=len(set(names)) or "manifest.json" not in names:
        raise ValueError("Invalid or duplicate snapshot entries")
    if sum(i.file_size for i in infos)>MAX_TOTAL:
        raise ValueError("Snapshot exceeds total byte limit")
    if any(i.flag_bits&1 or i.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) or
           i.file_size<1 or i.file_size>(MAX_MANIFEST if i.filename=="manifest.json" else MAX_IMAGE) for i in infos):
        raise ValueError("Invalid snapshot entry size or format")
    data=json.loads(z.read("manifest.json"))
    if not isinstance(data,dict) or set(data)!={"schema","product","kind","settings","themes"} or type(data["schema"]) is not int or data["schema"] not in (1,2) or data["product"]!="ShiftMe" or data["kind"]!="full-library":
        raise ValueError("Unknown library snapshot schema")
    settings=Settings.decode(data["settings"])
    rows=data["themes"]
    if not isinstance(rows,list) or len(rows)>MAX_THEMES:
        raise ValueError("Invalid collection count")
    seen=set()
    expected={"manifest.json"}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"id","name","sha256"}:
            raise ValueError("Invalid collection metadata")
        ident=row["id"]
        if not isinstance(ident,str) or not ID.fullmatch(ident) or ident in seen:
            raise ValueError("Invalid or duplicate collection ID")
        seen.add(ident)
        safe_name(row["name"])
        hashes=row["sha256"]
        if not isinstance(hashes,dict):
            raise ValueError("Invalid collection digests")
        phases=phase_set(hashes,legacy=True)
        if data["schema"]==1 and phases!=LEGACY_PHASES:
            raise ValueError("Historical snapshot must contain four originals per collection")
        for phase,sha in hashes.items():
            if not isinstance(sha,str) or len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha):
                raise ValueError("Invalid image digest")
            expected.add(ident+"/"+phase+".image")
    if set(names)!=expected or (settings.theme!="horizon" and settings.theme not in seen):
        raise ValueError("Missing or unexpected snapshot entries")
    return settings,rows

def _archive_image(z,row,phase):
    data=z.read(row["id"]+"/"+phase+".image")
    if digest(data)!=row["sha256"][phase]:
        raise ValueError("Collection image digest mismatch")
    return data

def _images(z,row):
    return {phase:_archive_image(z,row,phase)
            for phase in phase_set(row["sha256"],legacy=True)}

def _verify_archive_image_stream(z,row,phase,check=None):
    """For integrity-only inspection, verify the ZIP CRC and SHA in blocks."""
    name=row["id"]+"/"+phase+".image"
    expected=z.getinfo(name).file_size
    size=0
    sha=hashlib.sha256()
    with z.open(name) as handle:
        while True:
            if check is not None:
                check()
            chunk=handle.read(1024*1024)
            if not chunk:
                break
            size+=len(chunk)
            if size>expected or size>MAX_IMAGE:
                raise ValueError("Collection image size mismatch")
            sha.update(chunk)
    if size!=expected or sha.hexdigest()!=row["sha256"][phase]:
        raise ValueError("Collection image digest mismatch")

def archive_digest(handle,on_progress=None):
    size=0
    if on_progress is not None:
        handle.seek(0,os.SEEK_END)
        size=max(1,handle.tell())
        on_progress(0,size)
    handle.seek(0)
    sha=hashlib.sha256()
    total=0
    while chunk:=handle.read(1024*1024):
        total+=len(chunk)
        if total>MAX_TOTAL+MAX_MANIFEST:
            raise ValueError("Snapshot exceeds file limit")
        sha.update(chunk)
        if on_progress is not None:
            on_progress(total,size)
    handle.seek(0)
    return sha.hexdigest()

def inspect_library(path, *, with_receipt=False, with_identity=False, progress=None):
    """Validate full payload, return counts and non-secret theme labels."""
    if with_identity and not with_receipt:
        raise ValueError("Content identity requires verified receipt")
    path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_TOTAL+MAX_MANIFEST:
        raise ValueError("Unsafe or oversized snapshot")
    with path.open("rb") as handle:
        preflight_zip(handle, 1+MAX_THEMES*len(PHASES))
        def notify(label,done,total):
            if progress is not None:
                progress(label,done,total)
        before=archive_digest(handle,lambda done,total:notify("Comprobando archivo",done,total)) if progress is not None else archive_digest(handle)
        with open_bounded_zip(handle, 1+MAX_THEMES*len(PHASES)) as z:
            settings,rows=_metadata(z)
            total=max(1,sum(len(row["sha256"]) for row in rows))
            done=0
            notify("Validando imágenes",done,total)
            for row in rows:
                for phase in phase_set(row["sha256"],legacy=True):
                    notify("Validando imágenes",done,total)
                    if with_receipt:
                        image=_archive_image(z,row,phase)
                        normalize(image)
                        del image
                    else:
                        _verify_archive_image_stream(z,row,phase,
                            lambda:notify("Validando imágenes",done,total) if progress is not None else None)
                    done+=1
                    notify("Validando imágenes",done,total)
        after=archive_digest(handle,lambda done,total:notify("Verificando que el archivo no cambió",done,total)) if progress is not None else archive_digest(handle)
        if after!=before:
            raise ValueError("Snapshot changed during preview")
        result=(settings,tuple(row["name"] for row in rows))
        if with_identity:
            return (*result,before,content_identity(settings,rows))
        return (*result,before) if with_receipt else result

def export_library(root,expected,dest,*,progress=None):
    root=Path(root)
    dest=_archive_path(root,dest)
    with exclusive(root/"settings.lock"):
        if load_settings(root)!=expected:
            raise ValueError("Settings changed; reopen export")
        if progress is None:
            _export_locked(root,expected,dest)
        else:
            _export_locked(root,expected,dest,progress=progress)

def _export_locked(root,expected,dest,*,progress=None):
    """Explicit export keeps the profile lock through publication."""
    return write_verified_library(root,expected,dest,progress=progress)

def write_verified_library(root,expected,dest,*,progress=None):
    """Write and verify a new archive at a caller-owned exclusive destination.

    A snapshot caller may use a private staging destination without holding
    settings.lock. It must confirm the captured profile before publication
    to the visible generation directory.
    """
    ids=_all_ids(root)
    if expected.theme!="horizon" and expected.theme not in ids:
        raise ValueError("Selected theme missing")
    fd,tmp=tempfile.mkstemp(prefix=".shiftme-library-",dir=dest.parent)
    os.close(fd)
    try:
        rows=[]
        total=0
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_STORED) as z:
            for index,ident in enumerate(ids):
                notify(progress,"Escribiendo colecciones",index,len(ids))
                # Validate every original, even when a regenerable BMP is damaged.
                # A missing/corrupt original still blocks publication.
                name,items=durable_original_items(root,ident)
                hashes={}
                for phase,data in items:
                    total+=len(data)
                    if total>MAX_TOTAL-MAX_MANIFEST:
                        raise ValueError("Library exceeds portable snapshot byte limit")
                    hashes[phase]=digest(data)
                    z.writestr(ident+"/"+phase+".image",data)
                    del data
                rows.append({"id":ident,"name":name,"sha256":hashes})
            notify(progress,"Escribiendo colecciones",len(ids),len(ids))
            header={"schema":2,"product":"ShiftMe","kind":"full-library","settings":expected.encode(),"themes":rows}
            z.writestr("manifest.json",json.dumps(header,ensure_ascii=False))
        with open(tmp,"rb+") as handle:
            handle.flush()
            os.fsync(handle.fileno())
        inspect_library(tmp,progress=progress)
        if _all_ids(root)!=ids:
            raise ValueError("Library changed during export; retry")
        notify(progress,"Publicando archivo verificado",0,1)
        publish_new(tmp,dest)
    finally:
        Path(tmp).unlink(missing_ok=True)

@contextmanager
def stage_library(root,path,expected_digest=None,*,reuse_at_capacity=False,progress=None):
    """Verify exact archive and decode every collection before promotion."""
    root=Path(root)
    path=Path(path)
    if path.is_symlink() or path.stat().st_size>MAX_TOTAL+MAX_MANIFEST:
        raise ValueError("Unsafe or oversized snapshot")
    with tempfile.TemporaryDirectory(prefix=".library-import-",dir=root) as tmp:
        stage=Path(tmp)
        with path.open("rb") as handle:
            if expected_digest is None:
                preflight_zip(handle, 1+MAX_THEMES*len(PHASES))
            before=archive_digest(handle,lambda d,t:notify(progress,"Verificando respaldo confirmado",d,t)) if progress is not None else archive_digest(handle)
            if expected_digest is not None and before!=expected_digest:
                raise ValueError("Snapshot changed after preview; reopen import")
            with open_bounded_zip(handle, 1+MAX_THEMES*len(PHASES)) as z:
                settings,rows=_metadata(z)
                sizes={row["id"]:sum(z.getinfo(row["id"]+"/"+p+".image").file_size for p in row["sha256"]) for row in rows}
                reused={}
                try:
                    ensure_capacity(root,len(rows),sum(sizes.values()))
                except CapacityError:
                    if not reuse_at_capacity:
                        raise
                    # Only local generation recovery may reuse a live ID, and
                    # only if its complete name and exact original hashes match.
                    for row in rows:
                        try:
                            name,images=originals(root,row["id"])
                            if name==row["name"] and {p:digest(v) for p,v in images.items()}==row["sha256"]:
                                reused[row["id"]]=row["id"]
                        except (ValueError,OSError,KeyError,TypeError):
                            continue
                    new_rows=[row for row in rows if row["id"] not in reused]
                    ensure_capacity(root,len(new_rows),sum(sizes[row["id"]] for row in new_rows))
                mapping={}
                for index,row in enumerate(rows):
                    notify(progress,"Preparando colecciones",index,len(rows))
                    images=_images(z,row)
                    if row["id"] in reused:
                        name,current=originals(root,row["id"])
                        if name!=row["name"] or current!=images:
                            raise ValueError("Reused collection changed during recovery")
                    else:
                        mapping[row["id"]]=create_theme(stage,row["name"],images,historical=len(images)==len(LEGACY_PHASES))
            notify(progress,"Preparando colecciones",len(rows),len(rows))
            after=archive_digest(handle,lambda d,t:notify(progress,"Comprobando integridad final",d,t)) if progress is not None else archive_digest(handle)
            if after!=before:
                raise ValueError("Snapshot changed during import; reopen preview")
        selected="horizon" if settings.theme=="horizon" else (mapping|reused)[settings.theme]
        yield stage,mapping,Settings(settings.schedule,selected,False,settings.display_mode)

def promote_library(root,stage,mapping):
    """Append complete immutable directories; never overwrite existing collections."""
    count,total=library_usage(stage)
    if count!=len(mapping):
        raise ValueError("Staged library count mismatch")
    ensure_capacity(root,count,total)
    live=Path(root)/"themes"
    live.mkdir(exist_ok=True)
    if live.is_symlink() or (hasattr(live,"is_junction") and live.is_junction()):
        raise ValueError("Unsafe library directory")
    if any((live/i).exists() or (live/i).is_symlink() for i in mapping.values()):
        raise ValueError("Collection ID collision")
    for ident in mapping.values():
        os.rename(stage/"themes"/ident,live/ident)

def import_library(root,path,expected,*,expected_digest=None,progress=None):
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    with exclusive(root/"settings.lock"):
        if load_settings(root)!=expected:
            raise ValueError("Settings changed; reopen import")
        with stage_library(root,path,expected_digest,progress=progress) as (stage,mapping,restored):
            notify(progress,"Guardando colecciones verificadas",0,1)
            promote_library(root,stage,mapping)
            _save_settings(root,restored)
            if load_settings(root)!=restored:
                raise OSError("Restored settings verification failed")
            return restored,len(mapping)
