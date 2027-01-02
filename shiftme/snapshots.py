"""Automatic, verified, bounded generations of the full ShiftMe library."""
from dataclasses import dataclass
from datetime import datetime,timezone
import json
import os
import tempfile
from pathlib import Path
import re
import uuid
import zipfile
from .core import atomic_bytes,load_settings,read_settings,phase_set
from .full_backup import (_all_ids,write_verified_library,_metadata,_archive_image,_verify_archive_image_stream,archive_digest,
                          stage_library,promote_library,content_identity,verified_source_identity)
from .locking import exclusive
from .archive_publish import notify,publish_new
from .archive_preview import PreviewCancelled
from .library import normalize
from .recovery import receipt,bounded_settings_bytes,validate_theme

NAME=re.compile(r"generation-[0-9]{8}T[0-9]{12}Z-[0-9a-f]{32}\.shiftmelibrary")
MAX_GENERATION_FILES=32
ERRORS=(OSError,ValueError,KeyError,TypeError,RuntimeError,zipfile.BadZipFile)

@dataclass(frozen=True)
class Generation:
    path: Path
    settings: object
    count: int
    sha256: str
    content_id: str

def directory(root,*,create=True):
    path=Path(root)/"snapshots"
    if path.is_symlink() or (hasattr(path,"is_junction") and path.is_junction()):
        raise ValueError("Unsafe snapshot directory")
    if create:
        path.mkdir(parents=True,exist_ok=True)
    return path

def inspect(path,*,decode=False,progress=None):
    path=Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe generation path")
    with path.open("rb") as handle:
        before=archive_digest(handle,lambda d,t:notify(progress,"Comprobando generación",d,t)) if progress is not None else archive_digest(handle)
        with zipfile.ZipFile(handle) as z:
            settings,rows=_metadata(z)
            for index,row in enumerate(rows):
                notify(progress,"Validando colecciones históricas",index,len(rows))
                for phase in phase_set(row["sha256"],legacy=True):
                    if decode:
                        notify(progress,"Decodificando originales históricos",index,len(rows))
                        image=_archive_image(z,row,phase)
                        normalize(image)
                        del image
                    else:
                        _verify_archive_image_stream(z,row,phase,
                            (lambda:notify(progress,"Validando colecciones históricas",index,len(rows))) if progress is not None else None)
            # Semantic identity does not depend on ZIP timestamps.
            identity=content_identity(settings,rows)
        after=archive_digest(handle,lambda d,t:notify(progress,"Verificando generación",d,t)) if progress is not None else archive_digest(handle)
        if after!=before:
            raise ValueError("Generation changed during verification")
    return Generation(path,settings,len(rows),before,identity)

def inventory(root,*,progress=None,decode=False):
    folder=directory(root,create=False)
    if not folder.exists():
        return [],[]
    paths=sorted((p for p in folder.iterdir() if NAME.fullmatch(p.name)),reverse=True)
    if len(paths)>MAX_GENERATION_FILES:
        raise ValueError("Too many historical generations; manual review required")
    valid,damaged=[],[]
    for index,path in enumerate(paths):
        notify(progress,"Verificando generaciones locales",index,len(paths))
        try:
            valid.append(inspect(path,decode=decode,progress=progress) if decode or progress is not None else inspect(path))
        except PreviewCancelled:
            raise
        except ERRORS:
            damaged.append(path)
    return valid,damaged

def exact_digest(path,progress=None):
    """Confirm previously validated bytes without decoding the ZIP again."""
    path=Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe generation path")
    with path.open("rb") as handle:
        return archive_digest(handle,lambda d,t:notify(progress,"Verificando bytes históricos",d,t)) if progress is not None else archive_digest(handle)

def _retain_two(valid,*,progress=None):
    """Preflight the entire plan against previously verified exact digests."""
    if len(valid)<2:
        return
    for index,item in enumerate(valid):
        notify(progress,"Verificando retención",index,len(valid))
        if exact_digest(item.path,progress)!=item.sha256:
            raise ValueError("Generation changed; retention stopped")
    for item in valid[2:]:
        if exact_digest(item.path,progress)!=item.sha256:
            raise ValueError("Historical generation changed; retention stopped")
        item.path.unlink()

@dataclass(frozen=True)
class ProfileCapture:
    settings: object
    primary: str|None
    ids: tuple

def capture_profile(root):
    # Short cooperative lock. No image decoding, ZIP work or archive reads.
    with exclusive(root/"settings.lock"):
        settings=load_settings(root)
        primary=receipt(root)["settings.json"]
        if primary=="unreadable":
            raise ValueError("Primary settings cannot be captured")
        return ProfileCapture(settings,primary,tuple(_all_ids(root)))

def require_capture(root,capture):
    # Caller holds settings.lock for the final check and atomic publication.
    if (load_settings(root)!=capture.settings or
            receipt(root)["settings.json"]!=capture.primary or
            tuple(_all_ids(root))!=capture.ids):
        raise ValueError("El perfil cambió durante el respaldo; se conservan las generaciones anteriores.")

def generation_path(folder):
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return folder/("generation-"+stamp+"-"+uuid.uuid4().hex+".shiftmelibrary")

def publish_capture(root,capture,staged,item,folder):
    dest=generation_path(folder)
    with exclusive(root/"settings.lock"):
        require_capture(root,capture)
        publish_new(staged,dest)
    return Generation(dest,item.settings,item.count,item.sha256,item.content_id)

def seed_copy(source,destination,progress=None):
    """Create an independent copy of exact, previously verified archive bytes."""
    if source.path.is_symlink() or not source.path.is_file():
        raise ValueError("Unsafe seed generation")
    with source.path.open("rb") as reader,destination.open("xb") as writer:
        total=max(1,os.fstat(reader.fileno()).st_size)
        written=0
        while chunk:=reader.read(1024*1024):
            written+=len(chunk)
            if written>total:
                raise ValueError("Seed generation changed")
            writer.write(chunk)
            notify(progress,"Copiando segunda generación",written,total)
        writer.flush()
        os.fsync(writer.fileno())
    if written!=total or exact_digest(destination,progress)!=source.sha256:
        raise ValueError("Seed generation did not match verified source")
    return Generation(destination,source.settings,source.count,source.sha256,source.content_id)

def create_generation(root,*,progress=None):
    """Serialize generation writers, but never lock the profile during ZIP I/O.

    Published collections are append-only and originals immutable. Capture the
    settings and collection IDs, validate original bytes into a private archive,
    then compare the capture under settings.lock before exclusive publication.
    A changed profile cannot become the newest automatic generation. A safety
    pause may persist while this worker runs; existing generations survive.
    """
    root=Path(root)
    with exclusive(root/"snapshots.lock"):
        capture=capture_profile(root)
        settings=capture.settings
        if capture.primary is None and not capture.ids:
            return 0,0
        valid,damaged=inventory(root,progress=progress)
        notify(progress,"Comprobando originales actuales",0,1)
        same=(bool(valid) and valid[0].settings==settings and
              valid[0].count==len(capture.ids) and
              verified_source_identity(root,settings,progress=progress)==valid[0].content_id)
        if same and len(valid)>=2:
            with exclusive(root/"settings.lock"):
                require_capture(root,capture)
            _retain_two(valid,progress=progress)
            return 2,len(damaged)
        if len(valid)+len(damaged)>=MAX_GENERATION_FILES:
            raise ValueError("Generation retention limit reached; review damaged files")
        folder=directory(root)
        with tempfile.TemporaryDirectory(prefix=".generation-stage-",dir=folder) as tmp:
            stage=Path(tmp)
            if not same:
                path=stage/"new.shiftmelibrary"
                write_verified_library(root,settings,path,progress=progress)
                notify(progress,"Verificando nueva generación",0,1)
                item=inspect(path,progress=progress)
                # A stale/changed source is rejected before visible publication.
                if item.settings!=settings or item.count!=len(capture.ids):
                    raise ValueError("Generation does not match captured profile")
                valid.insert(0,publish_capture(root,capture,path,item,folder))
            if len(valid)==1 and len(damaged)+len(valid)<MAX_GENERATION_FILES:
                path=stage/"second.shiftmelibrary"
                seeded=seed_copy(valid[0],path,progress)
                valid.insert(0,publish_capture(root,capture,path,seeded,folder))
        _retain_two(valid,progress=progress)
        return min(len(valid),2),len(damaged)

def recovery_options(root,*,progress=None):
    state=receipt(root)
    valid,_=inventory(root,progress=progress,decode=True)
    if receipt(root)!=state:
        raise ValueError("Settings changed during recovery review")
    return [(item,state.copy()) for item in valid]

def restore_generation(root,item,expected_state,*,progress=None):
    """Explicitly restore a damaged/missing active profile; append new IDs.

    A readable primary with intact theme is never overwritten here.
    Original damaged settings and all surviving collections are preserved.
    """
    root=Path(root)
    path=Path(item.path)
    folder=directory(root)
    if path.parent.resolve()!=folder.resolve() or not NAME.fullmatch(path.name):
        raise ValueError("Not a local generation")
    with exclusive(root/"settings.lock"):
        if receipt(root)!=expected_state or "unreadable" in expected_state.values():
            raise ValueError("Settings changed or cannot be preserved")
        primary=root/"settings.json"
        if primary.exists():
            try:
                validate_theme(root,read_settings(primary))
            except ERRORS:
                pass
            else:
                raise ValueError("Primary is healthy; use explicit library import instead")
        with stage_library(root,path,item.sha256,reuse_at_capacity=True,progress=progress) as (stage,mapping,restored):
            if receipt(root)!=expected_state:
                raise ValueError("Settings changed during restore")
            if primary.exists():
                atomic_bytes(root/"recovery"/(uuid.uuid4().hex+".json"),bounded_settings_bytes(primary))
            notify(progress,"Restaurando biblioteca verificada",0,1)
            promote_library(root,stage,mapping)
            atomic_bytes(primary,(json.dumps(restored.encode(),indent=2)+"\n").encode())
            if load_settings(root)!=restored:
                raise OSError("Restored settings verification failed")
            return restored,len(mapping)
