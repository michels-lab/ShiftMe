"""Original procedural scene; no downloaded or proprietary assets."""
import struct
import os
from hashlib import sha256
from io import BytesIO
from PIL import Image
from .core import PHASES, bmp_info, bmp_header_info

PALETTES = {
    "midnight": ((4, 8, 25), (22, 30, 67), (20, 27, 54), (9, 16, 32), (164, 188, 225)),
    "noon": ((37, 139, 207), (210, 239, 250), (94, 138, 156), (49, 100, 103), (255, 252, 219)),
    "dawn": ((55, 58, 100), (245, 161, 140), (69, 69, 108), (33, 47, 72), (255, 225, 171)),
    "day": ((45, 115, 170), (186, 223, 233), (72, 115, 142), (30, 77, 86), (255, 247, 208)),
    "dusk": ((46, 42, 91), (246, 145, 82), (87, 55, 96), (37, 40, 66), (255, 207, 122)),
    "night": ((11, 18, 45), (62, 70, 113), (40, 45, 75), (18, 27, 47), (224, 233, 248)),
}

def scene(phase, w=960, h=540):
    top, bottom, far, near, orb = PALETTES[phase]
    stride = (w * 3 + 3) & ~3
    pixels = bytearray()
    peaks1 = ((0, .70), (.25, .36), (.48, .68), (.72, .41), (1, .66))
    peaks2 = ((0, .78), (.17, .61), (.43, .82), (.69, .63), (1, .80))
    def height(x, points):
        for (a, b), (c, d) in zip(points, points[1:]):
            if x <= c:
                return b + (d - b) * (x - a) / (c - a)
        return points[-1][1]
    cx, cy = .70, {"midnight":.16, "dawn":.49, "day":.32, "noon":.12, "dusk":.50, "night":.23}[phase]
    # Geometry depends on the column, not the row. Retain identical
    # floating-point expressions and classification order so even boundary
    # pixels and the full-resolution built-in wallpaper remain unchanged.
    columns = [(height(x/max(w-1,1),peaks1), height(x/max(w-1,1),peaks2),
                ((x/max(w-1,1)-cx)*w)**2) for x in range(w)]
    far,near,orb = (bytes(reversed(color)) for color in (far,near,orb))
    radius=(h*.075)**2
    padding=b"\0"*(stride-w*3)
    for y in reversed(range(h)):
        fy = y / max(h-1, 1)
        sky = bytes(reversed(tuple(int(a + (b-a)*fy) for a,b in zip(top,bottom))))
        dy=((fy-cy)*h)**2
        pixels.extend(b"".join(near if fy>=b else far if fy>=a else
                               orb if dx+dy<radius else sky for a,b,dx in columns))
        pixels.extend(padding)
    return struct.pack("<2sIHHI", b"BM", 54+len(pixels), 0, 0, 54) + struct.pack("<IiiHHIIiiII",40,w,h,1,24,0,len(pixels),0,0,0,0) + pixels

def fit_dimensions(w,h,max_w,max_h,*,upscale=False):
    if any(type(n) is not int or n<1 for n in (w,h,max_w,max_h)):
        raise ValueError("Invalid preview dimensions")
    ratio=min(max_w/w,max_h/h)
    if not upscale:
        ratio=min(1,ratio)
    return max(1,int(w*ratio)),max(1,int(h*ratio))


def encode_ppm(image):
    # Tk receives a bounded PPM; no per-pixel Python loop or BMP re-encoding.
    if image.mode!="RGB":
        image=image.convert("RGB")
    return (f"P6\n{image.width} {image.height}\n255\n".encode("ascii")
            +image.tobytes())


def _strip_preview_ppm(data,info,size):
    """Prefilter raw BMP strips instead of allocating a decoded 4K frame.

    BMP scanlines are bottom-up, padded, and BGR; align vertical reduction to
    source rows so adjacent strips never overlap or omit an input pixel.
    The box prefilter integrates every source pixel before Lanczos refinement.
    """
    w,h,offset,stride=info
    ow,oh=size
    fx=max(1,w//ow); fy=max(1,h//oh)
    rows=(h+fy-1)//fy
    # At most ~2 MiB of source scanline bytes per strip (one full reduction
    # group if larger), plus the bounded horizontal intermediate.
    chunk=max(fy,(min(128,2*1024*1024//stride)//fy)*fy)
    with Image.new("RGB",(ow,rows)) as horizontal:
        for top in range(0,h,chunk):
            count=min(chunk,h-top)
            start=offset+(h-top-count)*stride
            with Image.frombytes("RGB",(w,count),data[start:start+count*stride],
                                 "raw","BGR",stride,-1) as strip:
                with strip.reduce((fx,fy)) as coarse:
                    with coarse.resize((ow,coarse.height),Image.Resampling.LANCZOS) as reduced:
                        horizontal.paste(reduced,(0,top//fy))
        with horizontal.resize(size,Image.Resampling.LANCZOS) as result:
            return encode_ppm(result)


def preview_ppm(data, max_w=640, max_h=360):
    info=bmp_info(data)
    w,h,_,_=info
    size=fit_dimensions(w,h,max_w,max_h)
    if w*h>2_000_000 and size!=(w,h):
        return _strip_preview_ppm(data,info,size)
    with Image.open(BytesIO(data),formats=["BMP"]) as source:
        if size==source.size:
            return encode_ppm(source)
        # Native Pillow downsampling releases the Python pixel loop, preserves
        # aspect, avoids aliasing, and does not upscale low-resolution data.
        with source.resize(size,Image.Resampling.LANCZOS) as small:
            return encode_ppm(small)


def verified_file_preview_ppm(path,expected_digest,max_w,max_h,check=lambda:None):
    """Hash the exact bytes as they are consumed, not a second source read.

    Large normalized BMPs are read in bounded bottom-up scanline strips. The
    reduction groups match the top-down in-memory kernel, including odd edges.
    No full-resolution bytes or decoded image are retained for large previews.
    """
    check()
    with open(path,"rb") as source:
        length=os.fstat(source.fileno()).st_size
        header=source.read(54)
        info=bmp_header_info(header,length)
        w,h,offset,stride=info
        size=fit_dimensions(w,h,max_w,max_h)
        digest=sha256(header)
        def read_exact(count):
            check()
            data=source.read(count)
            if len(data)!=count:
                raise ValueError("Truncated BMP pixels")
            digest.update(data)
            return data
        def consume(count):
            while count:
                step=min(count,1024*1024)
                read_exact(step)
                count-=step
        consume(offset-54)
        if w*h<=2_000_000 or size==(w,h):
            pixels=read_exact(stride*h)
            consume(length-offset-stride*h)
            if source.read(1) or digest.hexdigest()!=expected_digest:
                raise ValueError("Theme image integrity mismatch")
            check()
            with Image.frombytes("RGB",(w,h),pixels,"raw","BGR",stride,-1) as image:
                if size==image.size:
                    return encode_ppm(image)
                with image.resize(size,Image.Resampling.LANCZOS) as reduced:
                    return encode_ppm(reduced)
        ow,oh=size
        fx=max(1,w//ow); fy=max(1,h//oh)
        rows=(h+fy-1)//fy
        chunk=max(fy,(min(128,2*1024*1024//stride)//fy)*fy)
        with Image.new("RGB",(ow,rows)) as horizontal:
            bottom=h
            # Match top-aligned reduction groups. The last partial group is
            # at the bottom of the displayed image, first in the BMP stream.
            while bottom:
                count=bottom%fy or min(chunk,bottom)
                top=bottom-count
                data=read_exact(count*stride)
                with Image.frombytes("RGB",(w,count),data,
                                     "raw","BGR",stride,-1) as strip:
                    with strip.reduce((fx,fy)) as coarse:
                        with coarse.resize((ow,coarse.height),Image.Resampling.LANCZOS) as reduced:
                            horizontal.paste(reduced,(0,top//fy))
                bottom=top
            consume(length-offset-stride*h)
            if source.read(1) or digest.hexdigest()!=expected_digest:
                raise ValueError("Theme image integrity mismatch")
            check()
            with horizontal.resize(size,Image.Resampling.LANCZOS) as result:
                return encode_ppm(result)
