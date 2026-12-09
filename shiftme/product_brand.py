"""Horizon product identity; derived from the selected canonical SVG, no network."""
from pathlib import Path
from io import BytesIO
import hashlib
import sys
from PIL import Image

ICON_PNG_SHA256="4d0c59ccde71682301fd9219bcc65b44e0cba898083a320f3c01aae4982acf98"
ICON_SVG_SHA256="2a0b84bc06ae048c083c5ab05c891c71af4450e643300a9900c567fde1afe6ab"
ICON_SIZES=(16,24,32,48,64,128,256)

def product_root():
    return Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parents[1]))/"branding"

def checked_bytes(name,digest,root=None):
    data=(Path(root) if root is not None else product_root()).joinpath(name).read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError("ShiftMe Horizon asset hash mismatch: "+name)
    return data

def product_image(size=256,*,root=None):
    checked_bytes("horizon.svg",ICON_SVG_SHA256,root)
    data=checked_bytes("horizon.png",ICON_PNG_SHA256,root)
    with Image.open(BytesIO(data)) as image:
        image.load()
        if image.size!=(256,256):
            raise ValueError("Unexpected Horizon icon dimensions")
        out=image.convert("RGBA")
    if size!=256:
        out=out.resize((size,size),Image.Resampling.LANCZOS)
    return out

def write_ico(destination,*,root=None):
    """Create seven standard Windows icon frames from the same checked raster."""
    dest=Path(destination)
    dest.parent.mkdir(parents=True,exist_ok=True)
    product_image(root=root).save(dest,format="ICO",sizes=[(n,n) for n in ICON_SIZES])
    return dest

def tk_product_icon(parent,size=48):
    from PIL import ImageTk
    return ImageTk.PhotoImage(product_image(size),master=parent)
