"""Curated six-frame art catalog; never synthesize placeholder wallpaper."""
import hashlib
import json
import re
from io import BytesIO
from pathlib import Path
from PIL import Image
from .core import PHASES
from .library import read_bounded,safe_name
from .product_brand import product_root
from .archive_publish import notify
from .theme_draft import ThemeDraft

ID=re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
DIGEST=re.compile(r"[0-9a-f]{64}")

def catalog_root():
    return product_root()/"wallpaper-packs"

def catalog(root=None):
    root=Path(root) if root is not None else catalog_root()
    manifest=root/"catalog.json"
    if not manifest.exists():
        return {}
    raw=read_bounded(manifest,128*1024)
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!={"schema","packs"} or type(obj["schema"]) is not int or obj["schema"]!=1 or not isinstance(obj["packs"],list) or len(obj["packs"])>32:
        raise ValueError("Catálogo de fondos inválido")
    result={}
    for row in obj["packs"]:
        if not isinstance(row,dict) or set(row)!={"id","name","description","dimensions","images"}:
            raise ValueError("Entrada de catálogo inválida")
        key=row["id"]
        if not isinstance(key,str) or not ID.fullmatch(key) or key in result:
            raise ValueError("Identificador de colección inválido")
        safe_name(row["name"])
        if not isinstance(row["description"],str) or not 1<=len(row["description"].strip())<=240:
            raise ValueError("Descripción de colección inválida")
        size=row["dimensions"]
        if (not isinstance(size,list) or len(size)!=2 or any(type(v) is not int for v in size)
                or not 1920<=size[0]<=4096 or not 1080<=size[1]<=4096 or size[0]*9!=size[1]*16):
            raise ValueError("Colección oficial: resolución 16:9 de al menos 1920×1080")
        if not isinstance(row["images"],dict) or set(row["images"])!=set(PHASES):
            raise ValueError("Una colección oficial requiere seis fases exactas")
        hashes=set()
        for phase,entry in row["images"].items():
            if (not isinstance(entry,dict) or set(entry)!={"file","sha256"}
                    or entry["file"] not in (phase+".jpg",phase+".png")
                    or not isinstance(entry["sha256"],str) or not DIGEST.fullmatch(entry["sha256"])
                    or entry["sha256"] in hashes):
                raise ValueError("Archivo o huella de fase inválidos")
            hashes.add(entry["sha256"])
        result[key]=row
    return result

def available_templates(root=None):
    return {key:(row["name"],row["description"]) for key,row in catalog(root).items()}

def starter_draft(template,progress=None,*,root=None):
    root=Path(root) if root is not None else catalog_root()
    row=catalog(root).get(template)
    if row is None:
        raise ValueError("Colección oficial no disponible")
    draft=ThemeDraft(row["name"])
    seen_pixels=set()
    for index,phase in enumerate(PHASES):
        notify(progress,"Leyendo arte original "+phase,index,len(PHASES))
        entry=row["images"][phase]
        path=root/template/entry["file"]
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            raise ValueError("Falta el archivo original: "+phase)
        data=read_bounded(path)
        if hashlib.sha256(data).hexdigest()!=entry["sha256"]:
            raise ValueError("Huella de imagen incorrecta: "+phase)
        with Image.open(BytesIO(data),formats=["JPEG","PNG"]) as image:
            if image.size!=tuple(row["dimensions"]) or getattr(image,"n_frames",1)!=1:
                raise ValueError("Dimensiones o número de fotogramas incorrectos: "+phase)
            image.load()
            pixels=hashlib.sha256(image.convert("RGB").tobytes()).digest()
        if pixels in seen_pixels:
            raise ValueError("Dos fases tienen el mismo contenido visual")
        seen_pixels.add(pixels)
        draft.replace(phase,data,entry["file"])
    notify(progress,"Seis originales verificados",len(PHASES),len(PHASES))
    return draft
