"""Immutable named collections, original bytes, bounded local decoding."""
from dataclasses import dataclass
from pathlib import Path
from io import BytesIO
import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from PIL import Image, ImageOps
from .core import PHASES, LEGACY_PHASES, NEW_PHASES, phase_set, MAX_IMAGE, atomic_bytes, bmp_info, bmp_header_info, read_bmp, Settings
from .archive_publish import notify
from .archive_preview import PreviewCancelled

MAX_THEMES = 64
MAX_TOTAL = 1024*1024*1024
MAX_MANIFEST = 262144
MAX_PIXELS = 32_000_000
MAX_SIDE = 8192
MAX_BMP_SIDE = 4096
FORMATS = {"BMP", "JPEG", "PNG"}
ID = re.compile(r"[0-9a-f]{32}")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read_bounded(path, limit=MAX_IMAGE):
    with Path(path).open("rb") as handle:
        data = handle.read(limit+1)
    if not data or len(data)>limit:
        raise ValueError("Empty or oversized file")
    return data

def safe_name(name):
    if not isinstance(name,str) or not name.strip() or len(name.strip())>80 or any(ord(c)<32 for c in name):
        raise ValueError("Theme name must have 1–80 visible characters")
    return name.strip()

def normalize(data):
    if not data or len(data)>MAX_IMAGE:
        raise ValueError("Image exceeds byte limit")
    try:
        # Restrict decoder formats before parsing and bound decompression.
        with Image.open(BytesIO(data), formats=sorted(FORMATS)) as image:
            if image.format not in FORMATS or getattr(image,"n_frames",1)!=1:
                raise ValueError("Use one static JPEG, PNG or BMP")
            w,h=image.size
            if not (1<=w<=MAX_SIDE and 1<=h<=MAX_SIDE and w*h<=MAX_PIXELS):
                raise ValueError("Image dimensions exceed safe limits")
            image.load()
            # Keep valid existing BMP unchanged within the normalized size bound.
            if image.format=="BMP" and max(w,h)<=MAX_BMP_SIDE:
                try:
                    bmp_info(data)
                    return data
                except ValueError:
                    pass
            corrected=ImageOps.exif_transpose(image)
            if "A" in corrected.getbands() or "transparency" in corrected.info:
                rgba=corrected.convert("RGBA")
                rgb=Image.new("RGB",rgba.size,(0,0,0))
                rgb.paste(rgba,mask=rgba.getchannel("A"))
            else:
                rgb=corrected.convert("RGB")
            rgb.thumbnail((MAX_BMP_SIDE,MAX_BMP_SIDE),Image.Resampling.LANCZOS)
            output=BytesIO()
            rgb.save(output,format="BMP")
            result=output.getvalue()
            bmp_info(result)
            return result
    except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("Unsupported or damaged image") from exc

@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    phase_count: int = len(PHASES)

def theme_dir(root, ident):
    Settings(theme=ident)
    if ident=="horizon":
        raise ValueError("Built-in theme has no custom directory")
    parent=Path(root)/"themes"
    folder=parent/ident
    if parent.is_symlink() or folder.is_symlink() or any(hasattr(p,"is_junction") and p.is_junction() for p in (parent,folder)):
        raise ValueError("Unsafe theme directory")
    return folder

def manifest_metadata(folder):
    """Parse the collection contract without reading every image.

    Full integrity checks remain mandatory for activation, archive creation
    and library-health scans. Preview reads validate only the selected image
    against this metadata, never accepting unbound modern bitmap bytes.
    """
    path=folder/"manifest.json"
    if path.is_symlink():
        raise ValueError("Unsafe theme manifest")
    if not path.exists():
        # A modern collection missing its integrity manifest is not legacy.
        if any((folder/(phase+".original")).exists() or (folder/(phase+".original")).is_symlink() for phase in PHASES):
            raise ValueError("Missing original-image manifest")
        # Historical unmanifested four-BMP layout only; never downgrade six-image data.
        if any((folder/(p+".bmp")).exists() or (folder/(p+".bmp")).is_symlink() for p in NEW_PHASES):
            raise ValueError("Missing six-image manifest")
        return {"schema":0,"name":"Tema "+folder.name[:8]}
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:
                raise ValueError("Duplicate theme manifest field")
            result[key]=value
        return result
    obj=json.loads(read_bounded(path,16384),object_pairs_hook=unique)
    if not isinstance(obj,dict) or type(obj.get("schema")) is not int or obj["schema"] not in (1,2):
        raise ValueError("Unknown theme schema")
    safe_name(obj.get("name"))
    entries=obj.get("images")
    phases=LEGACY_PHASES if obj["schema"]==1 else PHASES
    if not isinstance(entries,dict) or set(entries)!=set(phases):
        raise ValueError("Incomplete theme")
    for phase in phases:
        entry=entries[phase]
        if not isinstance(entry,dict) or any(
            not isinstance(entry.get(key),str) or not re.fullmatch(r"[0-9a-f]{64}",entry[key])
            for key in ("bmp_sha256","original_sha256")
        ):
            raise ValueError("Invalid image metadata")
    return obj

def verified_image(folder,obj,phase,suffix):
    """Read exact verified bytes once; do not reopen the selected preview."""
    if suffix not in (".bmp",".original") or phase not in PHASES:
        raise ValueError("Invalid image selection")
    if obj["schema"] in (0,1) and phase not in LEGACY_PHASES:
        raise ValueError("Colección histórica 4/6: agrega la imagen faltante mediante Duplicar.")
    if obj["schema"]==0 and suffix!=".bmp":
        raise ValueError("Historical original is the bitmap")
    p=folder/(phase+suffix)
    if p.is_symlink() or not p.is_file():
        raise ValueError("Unsafe or missing image")
    value=read_bounded(p)
    if obj["schema"]!=0:
        key="bmp_sha256" if suffix==".bmp" else "original_sha256"
        if digest(value)!=obj["images"][phase][key]:
            if suffix==".original":
                raise ValueError("Original integrity mismatch: "+phase)
            raise ValueError("Theme image integrity mismatch")
    if suffix==".bmp":
        bmp_info(value)
    return value

VERIFY_BLOCK = 1024 * 1024

def verify_image_stream(folder,obj,phase,suffix,check=None):
    """Verify bytes that do not need to be returned; bounded independent reads.

    The digest covers the entire file, including BMP padding/trailing bytes.
    Validate the same actual BMP header and byte count as verified_image.
    No trusted timestamp/metadata cache substitutes for content verification.
    """
    if suffix not in (".bmp",".original") or phase not in PHASES:
        raise ValueError("Invalid image selection")
    if obj["schema"] in (0,1) and phase not in LEGACY_PHASES:
        raise ValueError("Colección histórica 4/6: agrega la imagen faltante mediante Duplicar.")
    if obj["schema"]==0 and suffix!=".bmp":
        raise ValueError("Historical original is the bitmap")
    p=folder/(phase+suffix)
    if p.is_symlink() or not p.is_file():
        raise ValueError("Unsafe or missing image")
    expected=None if obj["schema"]==0 else obj["images"][phase][
        "bmp_sha256" if suffix==".bmp" else "original_sha256"]
    hasher=hashlib.sha256() if expected is not None else None
    size=0
    header=b""
    with p.open("rb") as handle:
        while True:
            if check is not None:
                check()
            chunk=handle.read(min(VERIFY_BLOCK,MAX_IMAGE+1-size))
            if not chunk:
                break
            size+=len(chunk)
            if size>MAX_IMAGE:
                raise ValueError("Empty or oversized file")
            if len(header)<54 and suffix==".bmp":
                header+=(chunk[:54-len(header)])
            if hasher is not None:
                hasher.update(chunk)
    if not size:
        raise ValueError("Empty or oversized file")
    if hasher is not None and hasher.hexdigest()!=expected:
        if suffix==".original":
            raise ValueError("Original integrity mismatch: "+phase)
        raise ValueError("Theme image integrity mismatch")
    if suffix==".bmp":
        bmp_header_info(header,size)
    if check is not None:
        check()


def _read_collection(folder,obj,*,retain_originals=False,selected_phase=None,check=None):
    """One traversal of exact hash-bound bytes; retain only requested data."""
    phases=PHASES if obj["schema"]==2 else LEGACY_PHASES
    originals={}
    selected=None
    for phase in phases:
        if check is not None:
            check()
        if retain_originals:
            # Export callers retain exact captured originals and preserve the
            # existing one-read-per-image contract.
            bmp=verified_image(folder,obj,phase,".bmp")
            if phase==selected_phase:
                selected=bmp
            if check is not None:
                check()
            originals[phase]=bmp if obj["schema"]==0 else verified_image(folder,obj,phase,".original")
        else:
            if phase==selected_phase:
                selected=verified_image(folder,obj,phase,".bmp")
            else:
                verify_image_stream(folder,obj,phase,".bmp",check)
            if obj["schema"]!=0:
                verify_image_stream(folder,obj,phase,".original",check)
    if check is not None:
        check()
    return originals,selected

def verify_collection(folder,*,retain_originals=False,check=None):
    obj=manifest_metadata(folder)
    originals,_=_read_collection(folder,obj,retain_originals=retain_originals,check=check)
    return obj,originals

def activation_bitmap(root,ident,phase,*,check=None):
    """Validate all six originals and derived bitmaps; return exact selected bytes.

    The native transaction never reopens a user collection after this decision.
    The system path is a separate digest-bound generated file, not an original.
    """
    if phase not in PHASES:
        raise ValueError("Invalid phase")
    folder=theme_dir(root,ident)
    obj=manifest_metadata(folder)
    if obj["schema"]!=2:
        raise ValueError("Colección histórica 4/6: completa las seis imágenes mediante Duplicar antes de activar.")
    _,selected=_read_collection(folder,obj,selected_phase=phase,check=check)
    if manifest_metadata(folder)!=obj:
        raise ValueError("Collection manifest changed during verification")
    if check is not None:
        check()
    return selected

def manifest(folder,*,check=None):
    return verify_collection(folder,check=check)[0]

def preview_bitmap(root,ident,phase):
    folder=theme_dir(root,ident)
    return verified_image(folder,manifest_metadata(folder),phase,".bmp")

def library_health(root,*,progress=None):
    """Return valid collections and IDs of damaged/unsafe entries; never remove them."""
    result=[Theme("horizon","Horizon")]
    damaged=[]
    parent=Path(root)/"themes"
    if parent.is_symlink() or (hasattr(parent,"is_junction") and parent.is_junction()):
        raise ValueError("Unsafe library root")
    if not parent.exists():
        return result,damaged
    items=sorted(item for item in parent.iterdir() if ID.fullmatch(item.name))
    for index,item in enumerate(items):
        notify(progress,"Verificando colecciones",index,len(items))
        if not item.is_dir() or item.is_symlink() or (hasattr(item,"is_junction") and item.is_junction()):
            damaged.append(item.name)
            continue
        try:
            check=(lambda:notify(progress,"Verificando colecciones",index,len(items))) if progress is not None else None
            obj=manifest(item,check=check)
            result.append(Theme(item.name,obj["name"],len(PHASES) if obj["schema"]==2 else len(LEGACY_PHASES)))
        except PreviewCancelled:
            raise
        except (ValueError,OSError,KeyError,TypeError):
            damaged.append(item.name)
    notify(progress,"Colecciones verificadas",len(items),len(items))
    return result,damaged

@dataclass(frozen=True)
class GallerySnapshot:
    themes: tuple
    damaged: tuple
    usage: tuple | None

def gallery_snapshot(root,progress=None):
    """Plain immutable result, suitable for a worker; never touches Tk."""
    themes,damaged=library_health(root,progress=progress)
    notify(progress,"Calculando capacidad",0,1)
    try:
        usage=library_usage(root)
    except (OSError,ValueError):
        usage=None
    notify(progress,"Galería comprobada",1,1)
    return GallerySnapshot(tuple(themes),tuple(damaged),usage)

def list_themes(root):
    return library_health(root)[0]

def library_usage(root):
    """Conservative count and original byte usage; never follows unsafe entries."""
    parent=Path(root)/"themes"
    if parent.is_symlink() or (hasattr(parent,"is_junction") and parent.is_junction()):
        raise ValueError("Unsafe library root")
    if not parent.exists():
        return 0,0
    count,total=0,0
    for folder in parent.iterdir():
        if not ID.fullmatch(folder.name):
            continue
        count+=1
        if folder.is_symlink() or not folder.is_dir() or (hasattr(folder,"is_junction") and folder.is_junction()):
            raise ValueError("Unsafe collection entry; capacity unknown")
        for phase in PHASES:
            original=folder/(phase+".original")
            p=original if original.exists() or original.is_symlink() else folder/(phase+".bmp")
            if p.is_symlink():
                raise ValueError("Unsafe collection file; capacity unknown")
            if p.exists():
                if not p.is_file():
                    raise ValueError("Unsafe collection file; capacity unknown")
                total+=p.stat().st_size
    return count,total

class CapacityError(ValueError):
    """An addition would exceed the existing portable backup limit."""


def ensure_capacity(root,additional_count,additional_bytes):
    if type(additional_count) is not int or type(additional_bytes) is not int or min(additional_count,additional_bytes)<0:
        raise ValueError("Invalid capacity request")
    count,total=library_usage(root)
    if count+additional_count>MAX_THEMES or total+additional_bytes>MAX_TOTAL-MAX_MANIFEST:
        raise CapacityError("La biblioteca superaría el límite de respaldo (64 colecciones / 1 GiB de originales). No se modificaron colecciones existentes.")
    return count,total

def create_theme(root,name,images,*,historical=False,progress=None):
    name=safe_name(name)
    phases=phase_set(images,legacy=historical)
    if any(not isinstance(v,bytes) or not v or len(v)>MAX_IMAGE for v in images.values()):
        raise ValueError("Choose six bounded images")
    ensure_capacity(root,1,sum(len(v) for v in images.values()))
    parent=Path(root)/"themes"
    parent.mkdir(parents=True,exist_ok=True)
    if parent.is_symlink() or (hasattr(parent,"is_junction") and parent.is_junction()):
        raise ValueError("Unsafe library root")
    ident=uuid.uuid4().hex
    stage=Path(tempfile.mkdtemp(prefix=".import-",dir=parent))
    try:
        entries={}
        for index,phase in enumerate(phases):
            notify(progress,"Preparando "+phase,index,len(phases)+1)
            original=images[phase]
            bmp=normalize(original)
            atomic_bytes(stage/(phase+".original"),original)
            atomic_bytes(stage/(phase+".bmp"),bmp)
            entries[phase]={"original_sha256":digest(original),"bmp_sha256":digest(bmp)}
        atomic_bytes(stage/"manifest.json",(json.dumps({"schema":2 if phases==PHASES else 1,"name":name,"images":entries},ensure_ascii=False)+"\n").encode())
        notify(progress,"Verificando colección completa",len(phases),len(phases)+1)
        manifest(stage)
        os.replace(stage,parent/ident)
        # No cancellable callback after the atomic publication boundary.
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return ident

def import_files(root,name,sources):
    if set(sources)!=set(PHASES):
        raise ValueError("Choose six images")
    # Exactly six bounded source files; input is never modified.
    return create_theme(root,name,{phase:read_bounded(sources[phase]) for phase in PHASES})

def image_path(root,ident,phase,*,complete=False):
    if phase not in PHASES:
        raise ValueError("Invalid phase")
    folder=theme_dir(root,ident)
    obj=manifest(folder)
    if complete and obj["schema"]!=2:
        raise ValueError("Colección histórica 4/6: completa las seis imágenes mediante Duplicar antes de activar.")
    # Historical previews expose only genuine originals; never synthesize missing phases.
    if obj["schema"] in (0,1) and phase not in LEGACY_PHASES:
        raise ValueError("Colección histórica 4/6: agrega la imagen faltante mediante Duplicar.")
    return folder/(phase+".bmp")

def require_complete(root,ident):
    if ident=="horizon":
        return
    if manifest(theme_dir(root,ident))["schema"]!=2:
        raise ValueError("Colección histórica 4/6: completa las seis imágenes mediante Duplicar antes de activar.")

def originals(root,ident):
    obj,images=verify_collection(theme_dir(root,ident),retain_originals=True)
    return obj["name"],images


def recoverable_originals(root,ident):
    """Verify and decode every independent original even if derived BMPs are bad."""
    folder=theme_dir(root,ident)
    obj=manifest_metadata(folder)
    if obj["schema"]==0:
        raise ValueError("No verified original-image manifest")
    phases=PHASES if obj["schema"]==2 else LEGACY_PHASES
    images={}
    for phase in phases:
        data=verified_image(folder,obj,phase,".original")
        normalize(data)
        images[phase]=data
    return obj["name"],images


def durable_originals(root,ident):
    """Back up irreplaceable bytes independently of regenerable BMP health."""
    folder=theme_dir(root,ident)
    marker=folder/"manifest.json"
    if marker.is_symlink():
        raise ValueError("Unsafe theme manifest")
    if marker.exists():
        return recoverable_originals(root,ident)
    # Canonical metadata parser rejects a modern collection without its
    # manifest; legacy data is verified and captured without reopening files.
    obj,images=verify_collection(folder,retain_originals=True)
    return obj["name"],images


def durable_original_items(root,ident):
    """Yield one verified original at a time for backup/identity writers.

    The selected manifest is captured once; independent originals are
    decoded exactly as in durable_originals. Legacy BMPs remain exact.
    The caller must exhaust the iterator before publishing any archive.
    """
    folder=theme_dir(root,ident)
    obj=manifest_metadata(folder)
    phases=PHASES if obj["schema"]==2 else LEGACY_PHASES
    def items():
        for phase in phases:
            data=verified_image(folder,obj,phase,".bmp" if obj["schema"]==0 else ".original")
            if obj["schema"]!=0:
                normalize(data)
            yield phase,data
            del data
        if manifest_metadata(folder)!=obj:
            raise ValueError("Collection manifest changed during verification")
    return obj["name"],items()
