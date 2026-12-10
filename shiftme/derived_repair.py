"""Explicit exact-hash repair of regenerable BMPs, without replacing originals."""
from dataclasses import dataclass,replace
from pathlib import Path
import json
from .core import PHASES,MAX_IMAGE,atomic_bytes,bmp_info,load_settings,_save_settings
from .library import theme_dir,read_bounded,digest,normalize,recoverable_originals,manifest
from .locking import exclusive
from .recovery import receipt
from .archive_publish import notify

def safe_path(path):
    if path.is_symlink() or (hasattr(path,"is_junction") and path.is_junction()):
        raise ValueError("Ruta de recuperación no segura")
    return path

def bounded_existing(path):
    safe_path(path)
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError("La imagen derivada no es un archivo")
    with path.open("rb") as f:
        data=f.read(MAX_IMAGE+1)
    if len(data)>MAX_IMAGE:
        raise ValueError("Imagen dañada demasiado grande; requiere recuperación manual")
    return data

@dataclass(frozen=True)
class RepairPlan:
    ident: str
    manifest_sha: str
    damaged: tuple

def _inspect(root,ident,progress=None):
    folder=theme_dir(root,ident)
    raw=read_bounded(safe_path(folder/"manifest.json"),16384)
    obj=json.loads(raw)
    _,images=recoverable_originals(root,ident)
    if read_bounded(folder/"manifest.json",16384)!=raw:
        raise ValueError("El manifiesto cambió durante la revisión")
    damaged=[]; replacements={}
    for index,phase in enumerate(images):
        notify(progress,"Comprobando fase "+phase,index,len(images))
        entry=obj["images"][phase]
        if digest(images[phase])!=entry["original_sha256"]:
            raise ValueError("Original cambió durante la revisión")
        old=bounded_existing(folder/(phase+".bmp"))
        target=entry["bmp_sha256"]
        if old is not None and digest(old)==target:
            bmp_info(old)
            continue
        regenerated=normalize(images[phase])
        if digest(regenerated)!=target:
            raise ValueError("No se puede regenerar el BMP con el hash histórico; crea una copia nueva")
        damaged.append((phase,None if old is None else digest(old),target))
        replacements[phase]=regenerated
    return RepairPlan(ident,digest(raw),tuple(damaged)),replacements

def inspect_repair(root,ident,progress=None):
    return _inspect(root,ident,progress)[0]

def repair_derived(root,plan,expected,*,expected_receipt=None,progress=None):
    """Compare exact preview and current settings; preserve damaged bytes before write.

    The user explicitly consents to pause if the repaired collection is active.
    Each committed replacement is independently valid; interrupted repair is retryable.
    """
    root=Path(root)
    if not isinstance(plan,RepairPlan):
        raise ValueError("Vista previa de reparación inválida")
    with exclusive(root/"settings.lock"):
        current=load_settings(root)
        if expected_receipt is not None and receipt(root)!=expected_receipt:
            raise ValueError("Los archivos de ajustes cambiaron; revisa de nuevo")
        notify(progress,"Verificando reparación confirmada",0,1)
        if current!=expected:
            raise ValueError("Los ajustes cambiaron; revisa de nuevo")
        actual,replacements=_inspect(root,plan.ident)
        if actual!=plan:
            raise ValueError("La colección cambió después de revisar la reparación")
        if not plan.damaged:
            return 0,current
        folder=theme_dir(root,plan.ident)
        recovery=safe_path(root/"recovery")
        evidence=safe_path(recovery/"derived")
        archive=safe_path(evidence/plan.ident)
        # Preflight evidence paths and bytes before altering anything.
        originals={}
        for phase,old_hash,target in plan.damaged:
            path=folder/(phase+".bmp")
            data=bounded_existing(path)
            if (None if data is None else digest(data))!=old_hash:
                raise ValueError("La imagen derivada cambió")
            if data is not None:
                saved=safe_path(archive/(phase+"-"+old_hash+".bmp"))
                if saved.exists() and bounded_existing(saved)!=data:
                    raise ValueError("La evidencia de daño no coincide")
                originals[phase]=(saved,data)
        for saved,data in originals.values():
            if not saved.exists():
                atomic_bytes(saved,data)
            if bounded_existing(saved)!=data:
                raise OSError("No se pudo conservar la evidencia")
        paused=current
        if current.theme==plan.ident and current.automatic:
            paused=replace(current,automatic=False)
            _save_settings(root,paused)
            if load_settings(root)!=paused:
                raise OSError("No se confirmó la pausa de automatización")
        for index,(phase,old_hash,target) in enumerate(plan.damaged):
            notify(progress,"Reparando imágenes derivadas",index,len(plan.damaged))
            path=folder/(phase+".bmp")
            before=bounded_existing(path)
            if (None if before is None else digest(before))!=old_hash:
                raise ValueError("La imagen cambió antes de reparar")
            atomic_bytes(path,replacements[phase])
            if digest(read_bounded(path))!=target:
                raise OSError("No se confirmó el BMP reparado")
        manifest(folder)
        return len(plan.damaged),paused
