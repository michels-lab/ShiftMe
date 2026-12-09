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
from .core import PHASES, MAX_IMAGE, atomic_bytes, bmp_info, read_bmp, Settings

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

def theme_dir(root, ident):
    Settings(theme=ident)
    if ident=="horizon":
        raise ValueError("Built-in theme has no custom directory")
    parent=Path(root)/"themes"
    folder=parent/ident
    if parent.is_symlink() or folder.is_symlink() or any(hasattr(p,"is_junction") and p.is_junction() for p in (parent,folder)):
        raise ValueError("Unsafe theme directory")
    return folder

def manifest(folder):
    path=folder/"manifest.json"
    if path.is_symlink():
        raise ValueError("Unsafe theme manifest")
    if not path.exists():
        # Initial release candidate stored only four BMPs.
        for phase in PHASES:
            p=folder/(phase+".bmp")
            if p.is_symlink():
                raise ValueError("Unsafe image")
            read_bmp(p)
        return {"schema":0,"name":"Tema "+folder.name[:8]}
    obj=json.loads(read_bounded(path,16384))
    if not isinstance(obj,dict) or type(obj.get("schema")) is not int or obj["schema"]!=1:
        raise ValueError("Unknown theme schema")
    safe_name(obj.get("name"))
    entries=obj.get("images")
    if not isinstance(entries,dict) or set(entries)!=set(PHASES):
        raise ValueError("Incomplete theme")
    for phase in PHASES:
        entry=entries[phase]
        if not isinstance(entry,dict):
            raise ValueError("Invalid image metadata")
        for suffix,key in [(".bmp","bmp_sha256"),(".original","original_sha256")]:
            p=folder/(phase+suffix)
            if p.is_symlink():
                raise ValueError("Unsafe image")
            value=read_bounded(p)
            if digest(value)!=entry.get(key):
                raise ValueError("Theme image integrity mismatch")
            if suffix==".bmp":
                bmp_info(value)
    return obj

def library_health(root):
    """Return valid collections and IDs of damaged/unsafe entries; never remove them."""
    result=[Theme("horizon","Horizon")]
    damaged=[]
    parent=Path(root)/"themes"
    if parent.is_symlink() or (hasattr(parent,"is_junction") and parent.is_junction()):
        raise ValueError("Unsafe library root")
    if not parent.exists():
        return result,damaged
    for item in sorted(parent.iterdir()):
        if not ID.fullmatch(item.name):
            continue
        if not item.is_dir() or item.is_symlink() or (hasattr(item,"is_junction") and item.is_junction()):
            damaged.append(item.name)
            continue
        try:
            obj=manifest(item)
            result.append(Theme(item.name,obj["name"]))
        except (ValueError,OSError,KeyError,TypeError):
            damaged.append(item.name)
    return result,damaged

def list_themes(root):
    return library_health(root)[0]

def create_theme(root,name,images):
    name=safe_name(name)
    if set(images)!=set(PHASES):
        raise ValueError("Choose four images")
    parent=Path(root)/"themes"
    parent.mkdir(parents=True,exist_ok=True)
    if parent.is_symlink() or (hasattr(parent,"is_junction") and parent.is_junction()):
        raise ValueError("Unsafe library root")
    ident=uuid.uuid4().hex
    stage=Path(tempfile.mkdtemp(prefix=".import-",dir=parent))
    try:
        entries={}
        for phase in PHASES:
            original=images[phase]
            bmp=normalize(original)
            atomic_bytes(stage/(phase+".original"),original)
            atomic_bytes(stage/(phase+".bmp"),bmp)
            entries[phase]={"original_sha256":digest(original),"bmp_sha256":digest(bmp)}
        atomic_bytes(stage/"manifest.json",(json.dumps({"schema":1,"name":name,"images":entries},ensure_ascii=False)+"\n").encode())
        manifest(stage)
        os.replace(stage,parent/ident)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return ident

def import_files(root,name,sources):
    if set(sources)!=set(PHASES):
        raise ValueError("Choose four images")
    # At most four bounded source files; input is never modified.
    return create_theme(root,name,{phase:read_bounded(sources[phase]) for phase in PHASES})

def image_path(root,ident,phase):
    if phase not in PHASES:
        raise ValueError("Invalid phase")
    folder=theme_dir(root,ident)
    manifest(folder)
    return folder/(phase+".bmp")

def originals(root,ident):
    folder=theme_dir(root,ident)
    obj=manifest(folder)
    suffix=".original" if obj["schema"]==1 else ".bmp"
    return obj["name"],{phase:read_bounded(folder/(phase+suffix)) for phase in PHASES}


def recoverable_originals(root,ident):
    """Verify all four independent original digests, even if a derived BMP is bad."""
    folder=theme_dir(root,ident)
    path=folder/"manifest.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("No verified original-image manifest")
    obj=json.loads(read_bounded(path,16384))
    if not isinstance(obj,dict) or type(obj.get("schema")) is not int or obj["schema"]!=1:
        raise ValueError("No verified original-image manifest")
    name=safe_name(obj.get("name"))
    entries=obj.get("images")
    if not isinstance(entries,dict) or set(entries)!=set(PHASES):
        raise ValueError("Incomplete original-image manifest")
    images={}
    for phase in PHASES:
        entry=entries[phase]
        p=folder/(phase+".original")
        if not isinstance(entry,dict) or p.is_symlink() or not p.is_file():
            raise ValueError("Unsafe or missing original")
        data=read_bounded(p)
        if digest(data)!=entry.get("original_sha256"):
            raise ValueError("Original integrity mismatch: "+phase)
        normalize(data)
        images[phase]=data
    return name,images
