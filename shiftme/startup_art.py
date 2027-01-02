"""Startup composition adapted from Michel's Life StartupSurface.cs.

The original product SVG and the approved square studio mark remain unchanged.
The checked-in Horizon raster is 256 px; scale the whole row together rather
than enlarging that raster above its native resolution.
"""
from dataclasses import dataclass
from math import hypot
from PIL import Image
from io import BytesIO
from .product_brand import checked_bytes, product_image

STUDIO_SHA256="ba8ebdf207b59e9056fbe04747248587872b483c6189c9309cf8f160ec694daf"
STARTUP_BG="#050816"
STARTUP_TEXT="#eff5ff"
STARTUP_MUTED="#c0cce3"

@dataclass(frozen=True)
class BrandLayout:
    unit:float
    side:int
    product_x:float
    studio_x:float
    logo_y:float
    title_y:float
    credit_y:float

def brand_layout(width,height,dpi):
    if min(width,height,dpi)<=0:
        raise ValueError("Invalid startup viewport")
    unit=min(dpi/96,width/400,height/240,256/160)
    cx=width/2
    top=(height-224*unit)/2
    return BrandLayout(unit,max(1,int(160*unit)),cx-96*unit,cx+96*unit,
                       top+80*unit,top+186.5*unit,top+213*unit)

def studio_image(size,root=None):
    data=checked_bytes("michels-lab-mark.png",STUDIO_SHA256,root)
    with Image.open(BytesIO(data)) as image:
        image.load()
        if image.size!=(1254,1254):
            raise ValueError("Unexpected official studio mark dimensions")
        return image.convert("RGBA").resize((size,size),Image.Resampling.LANCZOS)

def startup_images(side):
    return product_image(side),studio_image(side)

def ambient_background(width,height):
    """Vertical violet gradient and the two normalized reference halos."""
    if min(width,height)<=0:
        raise ValueError("Invalid startup background size")
    column=Image.new("RGB",(1,height))
    column.putdata([tuple(round(a+(b-a)*y/max(1,height-1))
                          for a,b in zip((15,7,36),(5,8,22))) for y in range(height)])
    out=column.resize((width,height))
    for bounds,color,opacity in (((-.15,-.32,1.3,1.25),(78,38,127),104),
                                 ((.20,.18,.60,.76),(100,65,130),54)):
        left,top,w,h=bounds
        x,y=round(left*width),round(top*height)
        w,h=max(1,round(w*width)),max(1,round(h*height))
        mask=Image.new("L",(96,96))
        mask.putdata([round(opacity*max(0,1-hypot((i%96-47.5)/47.5,(i//96-47.5)/47.5)))
                      for i in range(96*96)])
        out.paste(color,(x,y,x+w,y+h),mask.resize((w,h),Image.Resampling.BILINEAR))
    return out
