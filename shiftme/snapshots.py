"""Automatic, verified, bounded generations of the full ShiftMe library."""
from dataclasses import dataclass
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import uuid
import zipfile
from .core import atomic_bytes,load_settings,read_settings
from .full_backup import (_all_ids,_export_locked,_metadata,_images,archive_digest,
                          stage_library,promote_library,content_identity,verified_source_identity)
from .locking import exclusive
from .archive_publish import notify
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
                images=_images(z,row)
                if decode:
                    for image in images.values():
                        notify(progress,"Decodificando originales históricos",index,len(rows))
                        normalize(image)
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

def _retain_two(valid,*,progress=None):
    """Verify the entire deletion plan before removing any older archive."""
    if len(valid)<2:
        return
    for index,item in enumerate(valid):
        notify(progress,"Verificando retención",index,len(valid))
        if inspect(item.path).sha256!=item.sha256:
            raise ValueError("Generation changed; retention stopped")
    for item in valid[2:]:
        # Recheck immediately before deletion as well, never delete damaged data.
        if inspect(item.path).sha256!=item.sha256:
            raise ValueError("Historical generation changed; retention stopped")
        item.path.unlink()


def create_generation(root,*,progress=None):
    """Publish a new verified snapshot before pruning older healthy generations.

    Preserve damaged generations, don't rotate if source validation fails,
    and never touch arbitrary files in the directory.
    """
    root=Path(root)
    with exclusive(root/"settings.lock"):
        settings=load_settings(root)
        if not (root/"settings.json").exists() and not _all_ids(root):
            return 0,0
        valid,damaged=inventory(root,progress=progress)
        notify(progress,"Comprobando originales actuales",0,1)
        # A healthy unchanged profile needs no new archive, even when the
        # directory has reached its retention limit. Verify live originals
        # and both surviving archives before taking the no-write path.
        if (len(valid)>=2 and valid[0].settings==settings and
                valid[0].count==len(_all_ids(root)) and
                verified_source_identity(root,settings)==valid[0].content_id):
            _retain_two(valid,progress=progress)
            return 2,len(damaged)
        if len(valid)+len(damaged)>=MAX_GENERATION_FILES:
            raise ValueError("Generation retention limit reached; review damaged files")
        stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path=directory(root)/("generation-"+stamp+"-"+uuid.uuid4().hex+".shiftmelibrary")
        if progress is None:
            _export_locked(root,settings,path)
        else:
            _export_locked(root,settings,path,progress=progress)
        notify(progress,"Verificando nueva generación",0,1)
        new=inspect(path)
        # Never replace a surviving historical generation with identical state.
        if valid and valid[0].content_id==new.content_id:
            if len(valid)>=2:
                path.unlink()
            else:
                # Seed two independently readable copies even before another change.
                valid.insert(0,new)
        else:
            valid.insert(0,new)
        # On first durable change seed a second independently readable archive,
        # rather than relying on a later launch/change. A failed second write
        # preserves the first archive and all previous healthy evidence.
        if len(valid)==1 and len(damaged)+len(valid)<MAX_GENERATION_FILES:
            stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            second=directory(root)/("generation-"+stamp+"-"+uuid.uuid4().hex+".shiftmelibrary")
            if progress is None:
                _export_locked(root,settings,second)
            else:
                _export_locked(root,settings,second,progress=progress)
            notify(progress,"Verificando segunda generación",0,1)
            seeded=inspect(second)
            if seeded.content_id!=valid[0].content_id:
                raise ValueError("Source changed while seeding second generation; retention stopped")
            valid.insert(0,seeded)
        # Recheck both survivors before deleting only older verified generated archives.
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
