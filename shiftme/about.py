"""Product-first About using immutable approved public studio/author assets."""
from pathlib import Path
import hashlib
import json
import sys
import tkinter as tk
from time import monotonic, sleep
from tkinter import ttk
import webbrowser
from PIL import Image,ImageDraw,ImageFont,ImageTk
from . import __version__
from .product_brand import product_image
from .legal import open_viewer

ASSET_HASHES={
    "michel_duarte_avatar.jpg":"f17d80e7755d1f73d3425da4211cdafebfc3a425877e950e4d204f96c743b214",
    "michels-lab-lockup.png":"d03e8549af2cbcb04c2329029a02f0cd078972ce1b1ff948ef66c3aebe7d10f4",
}
NETWORKS=(("Instagram","instagram"),("Facebook","facebook"),("LinkedIn","linkedin"),("GitHub","github"),("Email","email"))
from .visual_theme import BG, CARD, TEXT, MUTED, ACCENT, BORDER, SURFACE, HOVER, hover_button

def asset_root():
    return Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parents[1]))/"branding"

def load_profile(root=None):
    root=Path(root or asset_root())
    data=json.loads((root/"developer-profile.json").read_text(encoding="utf-8"))
    for key in ("studio","developer","studioSlogan","copyright",*(k for _,k in NETWORKS)):
        if not isinstance(data.get(key),str) or not data[key]:
            raise ValueError("Missing approved About field: "+key)
    if data["studioSlogan"]!="TOOLS WITH IDENTITY.":
        raise ValueError("Studio slogan drift")
    if any(not data[k].startswith("https://") for _,k in NETWORKS if k!="email") or "@" not in data["email"]:
        raise ValueError("Invalid approved contact")
    return data

def asset_image(name,size,root=None):
    path=Path(root or asset_root())/name
    if hashlib.sha256(path.read_bytes()).hexdigest()!=ASSET_HASHES[name]:
        raise ValueError("Approved About asset hash mismatch: "+name)
    with Image.open(path) as image:
        image.load()
        result=image.convert("RGBA")
        result.thumbnail(size,Image.Resampling.LANCZOS)
        return result

def glyph(network):
    """Render equivalent small contact glyphs; no network requests or asset rewriting."""
    s=3
    image=Image.new("RGBA",(34*s,34*s),(0,0,0,0))
    d=ImageDraw.Draw(image)
    def xy(v): return tuple(round(x*s) for x in v)
    def rect(box,radius,outline=None,fill=None,width=1):
        d.rounded_rectangle(xy(box),radius=radius*s,outline=outline,fill=fill,width=width*s)
    def ellipse(box,outline=None,fill=None,width=1):
        d.ellipse(xy(box),outline=outline,fill=fill,width=width*s)
    white=TEXT
    rect((0,0,33,33),8,outline=BORDER,fill=CARD)
    if network=="Instagram":
        rect((8,8,26,26),5,outline=white,width=2)
        ellipse((12.5,12.5,21.5,21.5),outline=white,width=2)
        ellipse((22,10,24.7,12.7),fill=white)
    elif network in ("Facebook","LinkedIn"):
        word="f" if network=="Facebook" else "in"
        size=20 if network=="Facebook" else 12
        try: font=ImageFont.truetype("segoeuib.ttf",size*s)
        except OSError: font=ImageFont.load_default(size=size*s)
        d.text((17*s,17*s),word,font=font,fill=white,anchor="mm")
    elif network=="GitHub":
        ellipse((9,9,25,25),fill=white)
        d.polygon([xy(x) for x in ((10,12),(11,6),(15,10))],fill=white)
        d.polygon([xy(x) for x in ((24,12),(23,6),(19,10))],fill=white)
        rect((13,22,21,29),3,fill=white)
    elif network=="Email":
        rect((7,10,27,24),3,outline=white,width=2)
        d.line([xy(x) for x in ((8,11),(17,18),(26,11))],fill=white,width=2*s,joint="curve")
    else:
        raise ValueError("Unknown contact glyph")
    return image.resize((34,34),Image.Resampling.LANCZOS)

class About:
    def __init__(self,parent,*,opener=webbrowser.open,assets=None,on_close=None):
        self.profile=load_profile(assets)
        portrait=asset_image("michel_duarte_avatar.jpg",(130,160),assets)
        studio_source=asset_image("michels-lab-lockup.png",(250,100),assets)
        self.closed=False
        self.on_close=on_close
        self.window=tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title("Acerca de ShiftMe")
        self.window.configure(bg=BG)
        self.window.transient(parent)
        self.window.resizable(False,False)
        self.required=[]
        self.photos=[]
        self.links=[]
        self.legal_window=None
        self.opener=opener
        parent.update_idletasks()
        width=max(600,min(820,parent.winfo_width()-32))
        height=560  # Initial geometry; final height comes from measured content.
        screen_w,screen_h=parent.winfo_screenwidth(),parent.winfo_screenheight()
        x=max(0,min(parent.winfo_rootx()+12,screen_w-width-24))
        y=max(0,min(parent.winfo_rooty()+12,screen_h-height-56))
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        panel=tk.Frame(self.window,bg=BG,padx=16,pady=12)
        panel.pack(fill="both",expand=True)
        product=tk.Frame(panel,bg=BG)
        product.pack()
        self.product_logo=self.picture(product,product_image(44),bg=BG)
        self.product_logo.pack_configure(side="left",padx=(0,8))
        self.label(product,"ShiftMe",font=("Segoe UI",24,"bold"),color=ACCENT).pack_configure(side="left")
        self.label(panel,"Versión "+__version__+" · Fondos que cambian con tu día",font=("Segoe UI",11))
        self.label(panel,"Your day. Your atmosphere.",color=MUTED,font=("Segoe UI",9))
        self.label(panel,"Acerca del autor y el estudio",font=("Segoe UI",12,"bold"),pady=(9,4))
        paired=tk.Frame(panel,bg=CARD,padx=10,pady=10,highlightthickness=1,highlightbackground=BORDER)
        paired.pack(fill="x")
        paired.columnconfigure(0,weight=1)
        paired.columnconfigure(1,weight=1)
        # One geometry owner for both identities. Nested frames previously
        # could map the card before either author/studio subtree had painted.
        paired.columnconfigure(0,uniform="identity")
        paired.columnconfigure(1,uniform="identity")
        self.portrait=self.picture(paired,portrait,bg=CARD,grid=(0,0))
        self.author_name=self.label(paired,self.profile["developer"],font=("Segoe UI",12,"bold"),bg=CARD,grid=(1,0))
        self.label(paired,"Desarrollador",color=MUTED,bg=CARD,font=("Segoe UI",10),grid=(2,0))
        studio_source.thumbnail((min(250,width//2-36),100),Image.Resampling.LANCZOS)
        self.studio_logo=self.picture(paired,studio_source,bg=CARD,grid=(0,1))
        self.studio_name=self.label(paired,self.profile["studio"],font=("Segoe UI",12,"bold"),bg=CARD,grid=(1,1))
        self.label(paired,self.profile["studioSlogan"],font=("Segoe UI",10,"bold"),bg=CARD,grid=(2,1))
        contacts=tk.Frame(panel,bg=BG)
        contacts.pack(fill="x",pady=(8,4))
        for col in range(3): contacts.columnconfigure(col,weight=1,uniform="contacts")
        for n,(label,key) in enumerate(NETWORKS):
            url=self.profile[key] if key!="email" else "mailto:"+self.profile[key]
            image=ImageTk.PhotoImage(glyph(label),master=self.window)
            self.photos.append(image)
            button=tk.Button(contacts,text=label,image=image,compound="left",anchor="w",
                             padx=6,pady=2,fg=TEXT,bg=SURFACE,activebackground=HOVER,highlightthickness=1,highlightbackground=BORDER,highlightcolor=ACCENT,
                             activeforeground=ACCENT,relief="flat",font=("Segoe UI",10),
                             command=lambda u=url:self.opener(u))
            hover_button(button)
            button.grid(row=n//3,column=n%3,sticky="ew",padx=3,pady=2)
            self.required.append(button); self.links.append(button)
        self.label(panel,self.profile["copyright"],color=MUTED,font=("Segoe UI",9))
        self.label(panel,"Licencia de uso personal v2.0",color=MUTED,font=("Segoe UI",9))
        footer=ttk.Frame(panel)
        footer.pack(fill="x",pady=(6,0))
        self.legal_button=ttk.Button(footer,text="Licencias y avisos",command=self.open_legal)
        self.legal_button.pack(side="left")
        close=ttk.Button(footer,text="Cerrar",command=self.close)
        close.pack(side="right")
        self.required.extend((self.legal_button,close))
        self.window.bind("<Control-l>",lambda _:self.open_legal())
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.window.update_idletasks()
        # Measure after all fonts, images, padding and theme metrics resolve.
        # A fixed 560px height clipped the final controls on hosted Windows.
        width=max(width,panel.winfo_reqwidth())
        height=panel.winfo_reqheight()+4
        if width>screen_w-24 or height>screen_h-64:
            # Short screens use a tighter render-time layout; original photo
            # files remain immutable. Keep all controls visible.
            panel.configure(padx=10,pady=5)
            paired.configure(padx=6,pady=5)
            contacts.pack_configure(pady=(3,2))
            for w in (self.portrait,self.studio_logo):
                w.grid_configure(pady=0)
            portrait.thumbnail((100,110),Image.Resampling.LANCZOS)
            studio_source.thumbnail((200,65),Image.Resampling.LANCZOS)
            for w,source in ((self.portrait,portrait),(self.studio_logo,studio_source)):
                photo=ImageTk.PhotoImage(source,master=self.window)
                self.photos.append(photo)
                w.configure(image=photo)
            self.window.update_idletasks()
            width=max(min(width,screen_w-24),panel.winfo_reqwidth())
            height=panel.winfo_reqheight()+4
        x=max(0,min(parent.winfo_rootx()+12,screen_w-width-24))
        y=max(0,min(parent.winfo_rooty()+12,screen_h-height-56))
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        self.window.deiconify()
        self.window.update_idletasks()

    def open_legal(self):
        if self.legal_window is not None and self.legal_window.winfo_exists():
            self.legal_window.lift()
            return self.legal_window
        self.legal_window=open_viewer(self.window)
        return self.legal_window

    def close(self):
        """Destroy Tk-owned images and callbacks on the creating GUI thread."""
        if self.closed:
            return
        self.closed=True
        callback,self.on_close=self.on_close,None
        # Detach every Tcl image before dropping Python PhotoImage ownership.
        for widget in self.required:
            try:
                if "image" in widget.keys():
                    widget.configure(image="")
            except tk.TclError:
                pass
        self.photos.clear()
        self.required.clear()
        self.links.clear()
        self.portrait=self.studio_logo=self.product_logo=self.author_name=self.studio_name=None
        self.legal_window=None
        self.legal_button=None
        self.window.destroy()
        if callback is not None:
            callback(self)

    def label(self,parent,text,*,font=("Segoe UI",10),color=TEXT,bg=BG,pady=(0,0),grid=None):
        widget=tk.Label(parent,text=text,font=font,fg=color,bg=bg)
        if grid is None:
            widget.pack(pady=pady)
        else:
            widget.grid(row=grid[0],column=grid[1],pady=pady)
        self.required.append(widget)
        return widget

    def picture(self,parent,image,bg,grid=None):
        photo=ImageTk.PhotoImage(image,master=self.window)
        self.photos.append(photo)
        widget=tk.Label(parent,image=photo,bg=bg)
        if grid is None:
            widget.pack(pady=2)
        else:
            widget.grid(row=grid[0],column=grid[1],pady=2)
        self.required.append(widget)
        return widget

    def validate_layout(self):
        # A mapped Tk window is a window-manager event, not an idle task.
        # Only explicit QA calls wait for native geometry; opening the dialog
        # must never depend on synchronous assertions about its first frame.
        deadline=monotonic()+2.0
        previous=None
        widgets=(self.window,*self.required)
        while monotonic()<deadline:
            if self.closed or not self.window.winfo_exists():
                raise ValueError("Acerca de: ventana cerrada antes de comprobar el diseño.")
            self.window.update()
            self.window.update_idletasks()
            sample=tuple((w.winfo_ismapped(),w.winfo_rootx(),w.winfo_rooty(),
                          w.winfo_width(),w.winfo_height()) for w in widgets)
            ready=all(mapped and min(width,height)>1 for mapped,_,_,width,height in sample)
            if ready and sample==previous:
                break
            previous=sample if ready else None
            sleep(.015)
        else:
            raise ValueError("Acerca de: no se estabilizó la geometría de la ventana.")
        ox,oy=self.window.winfo_rootx(),self.window.winfo_rooty()
        width,height=self.window.winfo_width(),self.window.winfo_height()
        boxes=[]
        for w in self.required:
            x,y=w.winfo_rootx()-ox,w.winfo_rooty()-oy
            ww,hh=w.winfo_width(),w.winfo_height()
            if not w.winfo_ismapped() or min(ww,hh)<=1 or x<0 or y<0 or x+ww>width or y+hh>height:
                raise ValueError(f"Acerca de: control no visible: {w!s}; límites {(x,y,ww,hh)} / {(width,height)}.")
            boxes.append((x,y,x+ww,y+hh))
        for i,a in enumerate(boxes):
            for b in boxes[i+1:]:
                if max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3]):
                    raise ValueError("Acerca de: controles superpuestos.")
        if not self.portrait.cget("image") or not self.studio_logo.cget("image") or not self.product_logo.cget("image"):
            raise ValueError("Acerca de: imagen canónica no cargada.")
        if [x.cget("text") for x in self.links]!=[n for n,_ in NETWORKS] or not all(x.cget("image") for x in self.links):
            raise ValueError("Acerca de: iconos y nombres de contacto incompletos.")
        return True
