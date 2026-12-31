"""Independent rendered-workspace sanity check for the real Windows capture.

Palette ink in several independent control regions is necessary, not sufficient,
for a fully painted workspace. A large image delta or global variance alone
can accept stale Home pixels, erased controls and partially painted cards.
"""
from PIL import Image, ImageChops, ImageStat

# Actual ShiftMe UI foreground colors (tolerance permits antialiasing).
INK=((238,244,255),(154,168,198),(117,228,255))


def ink_rows(image,region):
    w,h=image.size
    x0,y0,x1,y1=region
    crop=image.crop((round(w*x0),round(h*y0),round(w*x1),round(h*y1))).convert("RGB")
    # Build the exact color-distance mask with Pillow's native operations.
    # Row sums then distinguish several separated controls from a single
    # bright title or a large old photograph.
    mask=Image.new("L",crop.size)
    for color in INK:
        diff=ImageChops.difference(crop,Image.new("RGB",crop.size,color))
        channels=[c.point(lambda n:255 if n<=16 else 0) for c in diff.split()]
        mask=ImageChops.lighter(mask,ImageChops.darker(channels[0],ImageChops.darker(channels[1],channels[2])))
    counts=[mask.crop((0,row,mask.width,row+1)).histogram()[255] for row in range(mask.height)]
    runs=0; active=False; empty=0; total=0
    for n in counts:
        if n>=8:
            total+=n
            if not active: runs+=1
            active=True;empty=0
        elif active:
            empty+=1
            if empty>=3: active=False
    return runs,total


def workspace_painted(image,surface):
    """Return reason on an implausibly empty region, otherwise None."""
    zones={
        "header-right":((.76,.045,.97,.13),1,25),
        "gallery-or-library-heading":((.035,.22,.35,.30),1,60),
    }
    if surface=="home":
        zones.update({
            "hero-heading":((.035,.31,.70,.39),1,60),
            "gallery-right":((.70,.22,.97,.30),1,45),
            "phase-controls":((.05,.77,.94,.87),1,180),
            "bottom-right-action":((.68,.84,.97,.93),1,65),
        })
    elif surface=="schedule":
        zones.update({
            "schedule-left":((.045,.34,.44,.78),4,220),
            "schedule-right":((.53,.34,.96,.78),4,220),
        })
    elif surface=="library":
        zones.update({
            "collections-buttons":((.05,.40,.46,.72),4,180),
            "backup-buttons":((.53,.40,.95,.72),4,180),
            "maintenance":((.06,.72,.95,.88),1,85),
        })
    else:
        raise ValueError("Unknown workspace")
    for name,(region,min_runs,min_ink) in zones.items():
        runs,ink=ink_rows(image,region)
        if runs<min_runs or ink<min_ink:
            return f"{surface}:{name} ({runs} ink bands, {ink} pixels)"
    return None


def stable_frame(previous,current):
    return previous.size==current.size and max(ImageStat.Stat(ImageChops.difference(previous,current)).mean)<.35
