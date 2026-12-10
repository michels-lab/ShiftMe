"""Original procedural scene; no downloaded or proprietary assets."""
import struct
from .core import PHASES, bmp_info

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
    silhouettes = [(height(x / max(w-1, 1), peaks1), height(x / max(w-1, 1), peaks2)) for x in range(w)]
    cx, cy = .70, {"midnight":.16, "dawn":.49, "day":.32, "noon":.12, "dusk":.50, "night":.23}[phase]
    for y in reversed(range(h)):
        fy = y / max(h-1, 1)
        sky = tuple(int(a + (b-a)*fy) for a,b in zip(top,bottom))
        row = bytearray()
        for x, (a,b) in enumerate(silhouettes):
            fx = x / max(w-1, 1)
            color = near if fy >= b else far if fy >= a else orb if ((fx-cx)*w)**2+((fy-cy)*h)**2 < (h*.075)**2 else sky
            row.extend(reversed(color))
        row.extend(b"\0" * (stride-len(row)))
        pixels.extend(row)
    return struct.pack("<2sIHHI", b"BM", 54+len(pixels), 0, 0, 54) + struct.pack("<IiiHHIIiiII",40,w,h,1,24,0,len(pixels),0,0,0,0) + pixels

def preview_ppm(data, max_w=640, max_h=360):
    w,h,offset,stride = bmp_info(data)
    ratio = min(max_w/w, max_h/h, 1)
    out_w,out_h = max(1,int(w*ratio)),max(1,int(h*ratio))
    pixels = bytearray()
    for y in range(out_h):
        src_y = h - 1 - min(h-1, int(y*h/out_h))
        for x in range(out_w):
            pos = offset + src_y*stride + min(w-1,int(x*w/out_w))*3
            pixels.extend(reversed(data[pos:pos+3]))
    return ("P6\n%d %d\n255\n" % (out_w,out_h)).encode("ascii") + pixels
