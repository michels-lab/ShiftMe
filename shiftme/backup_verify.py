"""Read-only portable backup verification; never restore or activate wallpaper."""
from dataclasses import dataclass
from pathlib import Path
from .archive_publish import notify
from .archive_preview import PreviewCancelled
from .core import PHASES, load_settings
from .full_backup import inspect_library,verified_source_identity
from .library import ID, MAX_THEMES, MAX_TOTAL, MAX_MANIFEST, digest as image_digest, durable_originals, library_usage
from .locking import exclusive
from .recovery import _read_exact
from .collection_import import _collection_contents
from .collection_transport import _materialize

@dataclass(frozen=True)
class Verification:
    kind: str
    collections: int
    sha256: str
    comparison: str
    matched: int|None=None

def collection_identity(name,images):
    return name,tuple(image_digest(images[phase]) for phase in PHASES)


def local_collection_identities(root,progress):
    """Compare durable original images, not the active wallpaper or schedule."""
    count,total=library_usage(root)
    if count>MAX_THEMES or total>MAX_TOTAL:
        raise ValueError("Local library capacity cannot be verified")
    parent=root/"themes"
    folders=sorted(p for p in parent.iterdir() if ID.fullmatch(p.name)) if parent.exists() else []
    identities=set()
    for i,folder in enumerate(folders):
        notify(progress,"Comparando originales locales",i,len(folders))
        name,images=durable_originals(root,folder.name)
        if set(images)==set(PHASES):
            identities.add(collection_identity(name,images))
    return identities


def verify_lot(root,path,progress=None):
    """Validate the complete ZIP envelope and all six original images per member.

    The archive is independently valid even if the local comparison is blocked.
    No thumbnail generation, import, settings change or activation is required.
    """
    with _materialize((path,),progress) as (files,digests,labels):
        identities=[]
        total=0
        for i,pack in enumerate(files):
            notify(progress,"Verificando seis originales: "+labels[i],i,len(files))
            name,images,_=_collection_contents(pack)
            total+=sum(map(len,images.values()))
            if total>MAX_TOTAL-MAX_MANIFEST:
                raise ValueError("El lote excede el límite de respaldo de originales.")
            identities.append(collection_identity(name,images))
    root=Path(root)
    matched=None
    comparison="unavailable"
    if root.is_dir() and not root.is_symlink() and not (hasattr(root,"is_junction") and root.is_junction()):
        try:
            with exclusive(root/"settings.lock"):
                local=local_collection_identities(root,progress)
                matched=sum(identity in local for identity in identities)
                comparison="contained" if matched==len(identities) else "partial" if matched else "different"
        except PreviewCancelled:
            raise
        except (OSError,ValueError,RuntimeError,KeyError,TypeError):
            pass
    notify(progress,"Verificación de lote terminada",len(identities),len(identities))
    return Verification("lot",len(identities),digests[0],comparison,matched)


def verify_backup(root,path,*,progress=None):
    path=Path(path)
    suffix=path.suffix.casefold()
    if suffix==".zip":
        return verify_lot(root,path,progress)
    if suffix==".shiftmelibrary":
        settings,names,digest,identity=inspect_library(path,with_receipt=True,with_identity=True,progress=progress)
        kind,count="library",len(names)
    elif suffix==".shiftme":
        notify(progress,"Validando colección portátil",0,1)
        settings,name,images,digest=_read_exact(path)
        notify(progress,"Colección portátil verificada",1,1)
        kind,count="selected",1
    else:
        raise ValueError("Selecciona un respaldo .shiftme, .shiftmelibrary o lote .zip")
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
    if result.kind=="lot":
        comparison=("No fue posible comparar la biblioteca local." if result.matched is None else
                    f"{result.matched} de {result.collections} paquetes tienen sus seis originales idénticos en la biblioteca local.")
        return (f"Lote ZIP verificado: {result.collections} paquetes de seis imágenes.\n"+comparison+
                "\nEl lote no es un respaldo de las preferencias ni una biblioteca completa.\n\nSHA-256:\n"+result.sha256+
                "\n\nNo se importó nada ni se cambió la automatización. Esta lectura no certifica el estado físico del dispositivo.")
    labels={
        "match":"Coincide con el perfil guardado actual.",
        "different":"Válido, pero no coincide con el perfil guardado actual (puede ser anterior o de otro equipo).",
        "unavailable":"Archivo válido; no fue posible comparar el perfil local."
    }
    scope="Biblioteca completa" if result.kind=="library" else "Colección y preferencias"
    return (f"{scope}: archivo verificado.\nColecciones: {result.collections}\n"
            +labels[result.comparison]+"\n\nSHA-256:\n"+result.sha256
            +"\n\nNo se importó nada ni se cambió la automatización. Esta lectura no certifica el estado físico del dispositivo.")
