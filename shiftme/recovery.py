"""Explicit recovery and bounded portable selected-theme bundles."""
from pathlib import Path
from dataclasses import replace
import hashlib
import json
import os
import uuid
import zipfile
import tempfile
from .core import (Settings, PHASES, MAX_IMAGE, atomic_bytes, read_settings,
                   load_settings, save_settings, _save_settings)
from .library import originals, create_theme, image_path, read_bounded, digest, normalize
from .locking import exclusive

LIMIT=4*MAX_IMAGE+65536
SLOTS=("settings.json","settings.backup1.json","settings.backup2.json")

def bounded_settings_bytes(path):
    path=Path(path)
    if path.is_symlink():
        raise ValueError("Unsafe settings link")
    with path.open("rb") as handle:
        data=handle.read(65537)
    if len(data)>65536:
        raise ValueError("Oversized settings")
    # Empty/truncated primaries are corrupt but preservable.
    return data

def receipt(root):
    out={}
    for name in SLOTS:
        p=Path(root)/name
        if p.is_symlink():
            out[name]="unreadable"
        elif p.exists():
            try:
                out[name]=digest(bounded_settings_bytes(p))
            except (OSError,ValueError):
                out[name]="unreadable"
        else:
            out[name]=None
    return out

def validate_theme(root,settings):
    if settings.theme!="horizon":
        for phase in PHASES:
            image_path(root,settings.theme,phase)

def candidates(root):
    result=[]
    state=receipt(root)
    for name in SLOTS[1:]:
        try:
            settings=read_settings(Path(root)/name)
            validate_theme(root,settings)
            result.append((name,settings,state))
        except (OSError,ValueError,KeyError,TypeError):
            continue
    return result

def restore(root,slot,expected):
    root=Path(root)
    if slot not in SLOTS[1:]:
        raise ValueError("Invalid recovery slot")
    with exclusive(root/"settings.lock"):
        if receipt(root)!=expected or "unreadable" in expected.values():
            raise ValueError("Recovery files changed or unreadable; reopen preview")
        p=root/SLOTS[0]
        try:
            if p.exists():
                validate_theme(root,read_settings(p))
            else:
                raise FileNotFoundError(p)
        except (OSError,ValueError,KeyError,TypeError):
            pass
        else:
            raise ValueError("Primary is readable; use explicit portable import instead")
        restored=replace(read_settings(root/slot),automatic=False)
        validate_theme(root,restored)
        # Preserve damaged bytes before promotion. Never overwrite a readable primary.
        if p.exists():
            atomic_bytes(root/"recovery"/(uuid.uuid4().hex+".json"),bounded_settings_bytes(p))
        atomic_bytes(p,(json.dumps(restored.encode(),indent=2)+"\n").encode())
        if read_settings(p)!=restored:
            raise OSError("Recovery verification failed")
        return restored

def export_selected(root,settings,destination):
    """No overwrites; verify ZIP before exclusive publication. No extraction paths."""
    validate_theme(root,settings)
    root=Path(root).resolve()
    dest=Path(destination).resolve()
    if dest.is_relative_to(root):
        raise ValueError("Choose an independent destination outside ShiftMe data")
    if dest.exists():
        raise FileExistsError("Choose a new file")
    name,images=("Horizon",{}) if settings.theme=="horizon" else originals(root,settings.theme)
    header={"schema":1,"product":"ShiftMe","name":name,"settings":settings.encode(),
            "sha256":{phase:digest(data) for phase,data in images.items()}}
    fd,tmp=tempfile.mkstemp(prefix=".shiftme-export-",dir=dest.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_STORED) as z:
            z.writestr("manifest.json",json.dumps(header,ensure_ascii=False))
            for phase,data in images.items():
                z.writestr(phase+".image",data)
        with open(tmp,"rb+") as h:
            h.flush()
            os.fsync(h.fileno())
        verify_bundle(tmp)
        # Hard-link staging to new path: no replace, no partial destination.
        os.link(tmp,dest)
    finally:
        os.unlink(tmp)

def _verify_handle(handle):
    try:
        with zipfile.ZipFile(handle) as z:
            infos=z.infolist()
            names=[x.filename for x in infos]
            allowed={"manifest.json"}|{p+".image" for p in PHASES}
            if len(names)!=len(set(names)) or "manifest.json" not in names or not set(names)<=allowed:
                raise ValueError("Unexpected or duplicate bundle entries")
            if any(x.file_size<1 or x.file_size>(65536 if x.filename=="manifest.json" else MAX_IMAGE) or x.flag_bits&1 or x.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) for x in infos):
                raise ValueError("Bundle entry exceeds limit or is encrypted")
            header=json.loads(z.read("manifest.json"))
            if not isinstance(header,dict) or type(header.get("schema")) is not int or header["schema"]!=1 or header.get("product")!="ShiftMe":
                raise ValueError("Unknown product or bundle schema")
            settings=Settings.decode(header["settings"])
            from .library import safe_name
            name=safe_name(header["name"])
            expected=set() if settings.theme=="horizon" else set(PHASES)
            if set(names)!={"manifest.json"}|{p+".image" for p in expected} or set(header["sha256"])!=expected:
                raise ValueError("Incomplete bundle")
            images={p:z.read(p+".image") for p in expected}
            if any(digest(data)!=header["sha256"][p] for p,data in images.items()):
                raise ValueError("Bundle digest mismatch")
            for image in images.values():
                normalize(image)
            return settings,name,images
    except (zipfile.BadZipFile,KeyError,TypeError,RuntimeError) as exc:
        raise ValueError("Invalid ShiftMe bundle") from exc

def _digest_handle(handle):
    handle.seek(0)
    result=hashlib.sha256()
    size=0
    while chunk:=handle.read(1024*1024):
        size+=len(chunk)
        if size>LIMIT:
            raise ValueError("Bundle too large")
        result.update(chunk)
    handle.seek(0)
    return result.hexdigest()

def _read_exact(path,expected_digest=None):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>LIMIT:
        raise ValueError("Unsafe or oversized selected bundle")
    with path.open("rb") as handle:
        before=_digest_handle(handle)
        if expected_digest is not None and before!=expected_digest:
            raise ValueError("Respaldo cambió después de la vista previa")
        settings,name,images=_verify_handle(handle)
        if _digest_handle(handle)!=before:
            raise ValueError("Bundle changed during verification")
        return settings,name,images,before

def verify_bundle(path):
    return _read_exact(path)[:3]

def inspect_selected(path):
    settings,name,_,digest=_read_exact(path)
    return settings,name,digest

def import_selected(root,path,expected,*,expected_digest=None):
    settings,name,images,_=_read_exact(path,expected_digest)
    root=Path(root)
    with exclusive(root/"settings.lock"):
        if load_settings(root)!=expected:
            raise ValueError("Settings changed; reopen import")
        ident=create_theme(root,name,images) if images else "horizon"
        restored=Settings(settings.schedule,ident,False,settings.display_mode)
        # As with full-library import, keep complete new collections if the
        # settings write fails; never delete user originals or a possibly active ID.
        try:
            _save_settings(root,restored)
        except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
            raise ValueError("No se confirmó la selección; la colección completa se conservó. Reabre ShiftMe: "+str(exc)) from exc
        if load_settings(root)!=restored:
            raise OSError("Restored settings verification failed")
        return restored
