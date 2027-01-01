"""Branded foreground startup, driven only by actual startup operations."""
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
from .about import asset_image
from .product_brand import product_image
from .visual_theme import BG, TEXT, MUTED, ACCENT, SURFACE
from .archive_preview import PreviewJob, wait_hidden
from .window_geometry import initial_geometry

TITLE = "ShiftMe — Inicio"

class StartupSplash:
    def __init__(self, window):
        self.parent=window
        window.withdraw()
        window=tk.Toplevel(window)
        self.window=window
        self.closed=False
        self.job=None
        self.photos=[]
        window.withdraw()
        window.configure(bg=BG)
        initial_geometry(window,(480,330),(360,275))
        self.frame=tk.Frame(window,bg=BG,padx=22,pady=13)
        self.frame.pack(fill="both",expand=True)
        self.identity=tk.Frame(self.frame,bg=BG)
        self.identity.pack(pady=(0,5))
        self.studio=self.picture(asset_image("michels-lab-lockup.png",(212,67)),parent=self.identity)
        self.studio.grid(row=0,column=0,padx=(0,18))
        product=tk.Frame(self.identity,bg=BG)
        product.grid(row=0,column=1)
        self.mark=self.picture(product_image(56),parent=product)
        self.mark.pack()
        tk.Label(product,text="ShiftMe",font=("Segoe UI",22,"bold"),fg=TEXT,bg=BG).pack()
        tk.Label(self.frame,text="Your day. Your atmosphere.",font=("Segoe UI",10),fg=MUTED,bg=BG).pack()
        self.stage=tk.StringVar(master=window,value="Preparando ShiftMe…")
        self.status=tk.Label(self.frame,textvariable=self.stage,bg=BG,fg=TEXT,wraplength=370)
        self.status.pack(pady=(10,4))
        style=ttk.Style(window)
        style.configure("Startup.Horizontal.TProgressbar",background=ACCENT,troughcolor=SURFACE)
        self.progress=ttk.Progressbar(self.frame,style="Startup.Horizontal.TProgressbar",maximum=100)
        self.progress.pack(fill="x",pady=(0,6))
        self.cancel_button=tk.Button(self.frame,text="Cancelar",bg=SURFACE,fg=TEXT,
                                     activebackground=SURFACE,activeforeground=ACCENT,
                                     relief="flat",command=self.cancel)
        self.cancel_button.pack()
        window.protocol("WM_DELETE_WINDOW",self.cancel)
        window.deiconify()
        window.update_idletasks()
        # Pixel-sized brand art plus native text metrics at the current DPI.
        initial_geometry(window,(max(480,self.frame.winfo_reqwidth()+12),
                                 max(330,self.frame.winfo_reqheight()+12)),(360,275))
        window.update_idletasks()
        # Title becomes discoverable by real packaged capture only after layout.
        window.title(TITLE)

    def picture(self,image,*,parent=None):
        photo=ImageTk.PhotoImage(image,master=self.window)
        self.photos.append(photo)
        return tk.Label(parent or self.frame,image=photo,bg=BG,borderwidth=0)

    def cancel(self):
        if self.job is not None and self.job.cancellable:
            self.job.cancel()
            self.cancel_button.configure(state="disabled")
            self.stage.set("Cancelando al terminar la lectura actual…")

    def update(self,label,done,total,changed):
        if self.closed:
            return
        if self.job is not None and self.job.cancelling:
            self.stage.set("Cancelando al terminar la lectura actual…")
        else:
            self.stage.set(label)
        self.progress.configure(value=max(0,min(100,100*done/total)))

    def run(self,operation,heading,*,cancellable=True):
        if self.closed or self.job is not None:
            raise RuntimeError("Inicio de ShiftMe no disponible")
        self.stage.set(heading)
        self.progress.configure(value=0)
        self.cancel_button.configure(state="normal" if cancellable else "disabled")
        self.job=PreviewJob(operation,cancellable=cancellable)
        try:
            return wait_hidden(self.window,self.job,self.update)
        finally:
            self.job=None
            self.cancel_button.configure(state="disabled")

    def close(self):
        if self.closed:
            return
        self.closed=True
        self.frame.destroy()
        self.photos.clear()
        self.window.destroy()
