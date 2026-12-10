"""Original offline starter artwork. Each template produces six distinct PNGs."""
from io import BytesIO
from random import Random
from PIL import Image,ImageDraw
from .core import PHASES
from .archive_publish import notify
from .theme_draft import ThemeDraft

TEMPLATES={
    "Costa":("Costa tranquila","Acantilados, mar y horizonte."),
    "Dunas":("Dunas doradas","Desierto minimalista de formas suaves."),
    "Órbita":("Órbita nocturna","Geometría planetaria y cielo profundo."),
}
SKIES={
    "midnight":((7,12,34),(36,45,82)),
    "dawn":((52,63,105),(251,172,135)),
    "day":((35,112,177),(171,218,229)),
    "noon":((36,151,213),(221,242,249)),
    "dusk":((62,47,105),(244,126,87)),
    "night":((12,20,48),(72,77,125)),
}
ORBS={
    "midnight":(0.22,0.15),"dawn":(0.25,0.48),"day":(0.40,0.25),
    "noon":(0.50,0.13),"dusk":(0.76,0.49),"night":(0.78,0.22),
}

def mix(a,b,amount):
    return tuple(round(x+(y-x)*amount) for x,y in zip(a,b))

def artwork(template,phase,size=(960,540)):
    if template not in TEMPLATES or phase not in PHASES:
        raise ValueError("Plantilla o fase desconocida")
    w,h=size
    if not 64<=w<=1920 or not 36<=h<=1080:
        raise ValueError("Dimensiones de plantilla inválidas")
    top,bottom=SKIES[phase]
    im=Image.new("RGB",(w,h))
    draw=ImageDraw.Draw(im)
    for y in range(h):
        draw.line((0,y,w,y),fill=mix(top,bottom,y/max(1,h-1)))
    dark=phase in ("midnight","night")
    def point(x,y):
        return int(x*w),int(y*h)
    def poly(points,color):
        draw.polygon([point(x,y) for x,y in points],fill=color)
    def ellipse(x,y,rx,ry,color):
        draw.ellipse((*point(x-rx,y-ry),*point(x+rx,y+ry)),fill=color)
    # Stars remain fixed spatially across dark phases.
    if dark or template=="Órbita":
        rng=Random(392)
        for _ in range(95):
            x,y=rng.uniform(0,1),rng.uniform(0,.59)
            tone=mix(top,(234,239,250),.65 if dark else .28)
            xx,yy=point(x,y)
            draw.ellipse((xx,yy,xx+1,yy+1),fill=tone)
    x,y=ORBS[phase]
    orb=(215,230,255) if dark else (255,238,186)
    if template=="Costa":
        ellipse(x,y,.054,.096,orb)
        sea=mix(top,(39,119,138),.56)
        draw.rectangle((0,int(.59*h),w,h),fill=sea)
        for index in range(13):
            yy=.61+index*.023
            width=.02+index*.018
            px=x+(.01 if index%2 else -.01)
            draw.line((*point(max(0,px-width),yy),*point(min(1,px+width),yy)),
                      fill=mix(sea,orb,.32),width=max(1,w//600))
        poly([(0,.49),(.13,.42),(.24,.59),(.38,.69),(.28,1),(0,1)],mix(top,(18,39,62),.65))
        poly([(.73,1),(.82,.73),(.92,.62),(1,.65),(1,1)],mix(top,(10,30,46),.82))
    elif template=="Dunas":
        ellipse(x,y,.069,.123,orb)
        palette=[mix(bottom,(120,72,77),.53),mix(bottom,(160,89,62),.65),mix(top,(129,70,51),.70)]
        import math
        for index,color in enumerate(palette):
            baseline=.60+index*.15
            points=[(j/80,baseline+.085*math.sin(j/80*6.5+index*1.7)) for j in range(81)]
            poly(points+[(1,1),(0,1)],color)
    else:
        # Planetary disc and rings are rendered using simple original geometry.
        cx,cy=.55,.48
        planet=mix(bottom,(106,112,177),.60)
        ellipse(cx,cy,.20,.355,planet)
        for index in range(5):
            rr=.28+index*.018
            box=(*point(cx-rr,cy-.13-index*.012),*point(cx+rr,cy+.13+index*.012))
            draw.arc(box,0,180,fill=mix(orb,planet,index*.12),width=max(1,w//480))
        ellipse(x,y,.026,.046,orb)
        poly([(0,.85),(.18,.76),(.37,.93),(.64,.83),(1,.90),(1,1),(0,1)],mix(top,(12,18,39),.68))
    out=BytesIO()
    im.save(out,format="PNG")
    return out.getvalue()

def starter_draft(template,progress=None):
    if template not in TEMPLATES:
        raise ValueError("Plantilla desconocida")
    draft=ThemeDraft(TEMPLATES[template][0])
    for index,phase in enumerate(PHASES):
        notify(progress,"Creando "+phase,index,len(PHASES))
        draft.replace(phase,artwork(template,phase),"Arte original de ShiftMe")
    notify(progress,"Seis imágenes listas",len(PHASES),len(PHASES))
    return draft
