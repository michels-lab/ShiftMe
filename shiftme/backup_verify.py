"""Read-only portable backup verification; never restore or activate wallpaper."""
from dataclasses import dataclass
from pathlib import Path
from .archive_publish import notify
from .archive_preview import PreviewCancelled
from .core import load_settings
from .full_backup import inspect_library,verified_source_identity
from .library import durable_originals
from .locking import exclusive
from .recovery import _read_exact

@dataclass(frozen=True)
class Verification:
    kind: str
    collections: int
    sha256: str
    comparison: str

def verify_backup(root,path,*,progress=None):
    path=Path(path)
    suffix=path.suffix.casefold()
    if suffix==".shiftmelibrary":
        settings,names,digest,identity=inspect_library(path,with_receipt=True,with_identity=True,progress=progress)
        kind,count="library",len(names)
    elif suffix==".shiftme":
        notify(progress,"Validando colección portátil",0,1)
        settings,name,images,digest=_read_exact(path,progress=progress)
        notify(progress,"Colección portátil verificada",1,1)
        kind,count="selected",1
    else:
        raise ValueError("Selecciona un respaldo .shiftme o .shiftmelibrary")
    root=Path(root)
    comparison="unavailable"
    # An invalid current profile must not make a valid external archive look
    # corrupt. Do not create an absent profile merely to compare it.
    if root.is_dir() and not root.is_symlink():
        try:
            notify(progress,"Comparando con el perfil guardado",0,1)
            with exclusive(root/"settings.lock"):
                current=load_settings(root)
                if kind=="library":
                    matches=verified_source_identity(root,current,progress=progress)==identity
                elif settings.theme=="horizon" and current.theme=="horizon":
                    matches=current==settings and not images
                elif current.theme=="horizon" or settings.theme=="horizon":
                    matches=False
                else:
                    local_name,local_images=durable_originals(root,current.theme)
                    matches=(current==settings and local_name==name and local_images==images)
                if load_settings(root)!=current:
                    raise ValueError("Current settings changed")
                comparison="match" if matches else "different"
        except PreviewCancelled:
            raise
        except (OSError,ValueError,RuntimeError,KeyError,TypeError):
            comparison="unavailable"
    notify(progress,"Verificación terminada",1,1)
    return Verification(kind,count,digest,comparison)

def summary(result):
    labels={
        "match":"Coincide con el perfil guardado actual.",
        "different":"Válido, pero no coincide con el perfil guardado actual (puede ser anterior o de otro equipo).",
        "unavailable":"Archivo válido; no fue posible comparar el perfil local."
    }
    scope="Biblioteca completa" if result.kind=="library" else "Colección y preferencias"
    return (f"{scope}: archivo verificado.\nColecciones: {result.collections}\n"
            +labels[result.comparison]+"\n\nSHA-256:\n"+result.sha256
            +"\n\nNo se importó nada ni se cambió la automatización. Esta lectura no certifica el estado físico del dispositivo.")
