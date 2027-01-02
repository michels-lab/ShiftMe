"""Independent rendered-workspace sanity check for the real Windows capture.

Palette ink in several independent control regions is necessary, not sufficient,
for a fully painted workspace. A large image delta or global variance alone
can accept stale Home pixels, erased controls and partially painted cards.
"""
from PIL import Image, ImageChops, ImageStat

# Actual ShiftMe UI foreground colors (tolerance permits antialiasing).
INK=((238,244,255),(154,168,198),(117,228,255))


def ink_rows(image,region,*,min_row_pixels=8):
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
        if n>=min_row_pixels:
            total+=n
            if not active: runs+=1
            active=True;empty=0
        elif active:
            empty+=1
            if empty>=3: active=False
    return runs,total


def about_painted(image):
    """Require both actual identity images and distinct contact/action bands."""
    width,height=image.size
    def crop(region):
        return image.crop(tuple(round(x*y) for x,y in zip(region,(width,height,width,height)))).convert("RGB")
    # A blank paired card previously passed global image variance; the portrait
    # and canonical studio lockup occupy different halves of the same card.
    for name,region,minimum in (
        ("portrait",(.11,.34,.44,.56),20),
        ("studio-lockup",(.55,.32,.90,.52),15),
    ):
        if max(ImageStat.Stat(crop(region)).stddev)<minimum:
            return "about:missing "+name
    for name,region,min_ink in (
        ("author-name",(.08,.55,.49,.68),80),
        ("studio-name-and-slogan",(.51,.48,.95,.68),80),
        ("first-contact-row",(.04,.69,.95,.75),60),
        ("second-contact-row",(.04,.75,.65,.81),60),
        ("footer-actions",(.03,.90,.97,.97),30),
    ):
        if ink_rows(image,region)[1]<min_ink:
            return "about:missing "+name
    return None


def splash_painted(image):
    """Require the *two* branded marks, separate captions and progress text.

    Global variance accepted a real black startup with unpainted white HWND
    rectangles. Bright saturated pixels cannot come from the dark gradient,
    plain text, or those white placeholder rectangles.
    """
    w,h=image.size
    def patch(region):
        return image.crop(tuple(round(a*b) for a,b in zip(region,(w,h,w,h)))).convert("RGB")
    for name,region in (("product-mark",(.11,.13,.49,.54)),
                        ("studio-mark",(.51,.13,.89,.54))):
        tile=patch(region)
        r,g,b=tile.split()
        maximum=ImageChops.lighter(r,ImageChops.lighter(g,b))
        minimum=ImageChops.darker(r,ImageChops.darker(g,b))
        mask=ImageChops.darker(maximum.point(lambda n:255 if n>=140 else 0),
                              ImageChops.subtract(maximum,minimum).point(lambda n:255 if n>=40 else 0))
        if mask.histogram()[255]<max(30,tile.width*tile.height*.012):
            return "splash:missing "+name
    for name,region,minimum in (
        ("product-title",(.08,.45,.49,.74),35),
        ("studio-title",(.51,.45,.93,.74),35),
        ("startup-status",(.08,.71,.92,.90),30),
    ):
        if ink_rows(image,region)[1]<minimum:
            return "splash:missing "+name
    # Unpainted native child windows were nearly solid white, not the dark
    # progress/status area. This is independent of logo and text evidence.
    bottom=patch((.06,.72,.94,.96))
    r,g,b=bottom.split()
    white=ImageChops.darker(r,ImageChops.darker(g,b)).point(lambda n:255 if n>=245 else 0)
    if white.histogram()[255]>bottom.width*bottom.height*.10:
        return "splash:unpainted controls"
    return None


def black_control_region(image):
    """Detect erased HWND-sized rectangles independently of wallpaper color.

    Only fixed header/control zones are checked, never the artwork well.
    The owner's capture contained multiple near-zero RGB blocks even while
    footer text was valid. ShiftMe's intentional dark chrome is not black.
    """
    w,h=image.size
    if min(w,h)<300:
        return None
    for name,region in (
        ("product-header",(.025,.065,.235,.14)),
        ("header-actions",(.56,.065,.95,.13)),
        ("primary-navigation",(.025,.15,.32,.20)),
    ):
        tile=image.crop(tuple(round(a*b) for a,b in zip(region,(w,h,w,h)))).convert("RGB")
        r,g,b=tile.split()
        maximum=ImageChops.lighter(r,ImageChops.lighter(g,b))
        near_black=maximum.point(lambda n:255 if n<=5 else 0)
        if near_black.histogram()[255]>=tile.width*tile.height*.75:
            return "erased native controls: "+name
    return None


def workspace_painted(image,surface):
    """Return reason on an implausibly empty region, otherwise None."""
    if surface=="about":
        return about_painted(image)
    if surface=="splash":
        return splash_painted(image)
    erased=black_control_region(image)
    if erased:
        return surface+":"+erased
    width,height=image.size
    def at(x0,y0,x1,y1):
        return (x0/width,y0/height,x1/width,y1/height)
    # Hosted captures use system-aware 96 DPI and fixed native controls.
    # Left header gap must remain clear after a wide resize: duplicate old
    # header controls formerly passed all broad ink checks.
    if width>=800 and ink_rows(image,at(310,45,width-365,85))[1]>20:
        return f"{surface}:stale header controls"
    zones={
        "header-right":((.76,.045,.97,.13),1,25),
        "gallery-or-library-heading":((.035,.22,.35,.30),1,60),
    }
    if surface=="home":
        zones.update({
            "hero-heading":((.035,.31,.70,.39),1,60),
            "gallery-right":((.80,.255,.96,.30),1,45),
            "phase-controls":((.05,.77,.94,.87),1,180),
            "bottom-right-action":((.84,.84,.97,.93),1,30),
            "right-phase-control":((.85,.77,.97,.84),1,8),
            "right-phase-title":((.85,.37,.97,.42),1,12),
        })
        if width>=800 and ink_rows(image,at(517,189,645,208))[1]>30:
            return "home:stale gallery button"
        # A compact preview card copied into a wider window can still have
        # valid control text; check the real card extends to the right inset.
        strip=image.crop((round(width*.947),302,round(width*.958),510)).convert("RGB")
        colors=strip.getcolors(strip.width*strip.height) or []
        covered=sum(n for n,c in colors if c==(16,23,42))
        if covered<strip.width*strip.height*.65:
            return "home:preview card does not span viewport"
    elif surface=="schedule":
        zones.update({
            "schedule-heading":(at(35,270,240,300),1,60),
            "first-phase-caption":(at(35,315,200,337),1,8),
            "fourth-phase-caption":(at(35,379,200,401),1,8),
            "automatic-checkbox":(at(35,454,170,480),1,20),
            "startup-checkbox":(at(170,454,335,480),1,15),
            "monitor-control":(at(35,486,163,515),1,15),
            "schedule-left":((.045,.34,.44,.78),5,80),
            "schedule-right":((.53,.34,.96,.78),5,80),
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
        # Small native labels can be entirely legible with only a few
        # near-palette pixels per scanline (ClearType/antialiasing). Keep
        # the independent region and total-ink requirement; do not treat
        # a missing label as a passing wide card.
        runs,ink=ink_rows(image,region,min_row_pixels=3 if name=="right-phase-control" else 8)
        if runs<min_runs or ink<min_ink:
            return f"{surface}:{name} ({runs} ink bands, {ink} pixels)"
    return None


def stable_frame(previous,current,client_box=None):
    if previous.size!=current.size:
        return False
    if client_box is not None:
        x0,y0,x1,y1=client_box
        if not (0<=x0<x1<=current.width and 0<=y0<y1<=current.height):
            raise ValueError("Invalid native client bounds")
        previous,current=previous.crop(client_box),current.crop(client_box)
    return max(ImageStat.Stat(ImageChops.difference(previous,current)).mean)<.35
