"""Branded foreground startup, driven only by actual startup operations."""
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
from .startup_art import (STARTUP_BG,STARTUP_TEXT,STARTUP_MUTED,brand_layout,
                          startup_images,ambient_background)
from .visual_theme import ACCENT, SURFACE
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
        self._redraw_after=None
        self._drawn=None
        window.withdraw()
        window.attributes("-alpha",0.0)
        window.configure(bg=STARTUP_BG)
        scale=min(1.6,max(1.0,window.winfo_fpixels("1i")/96))
        initial_geometry(window,(round(480*scale),round(370*scale)),(360,310))
        self.frame=tk.Frame(window,bg=STARTUP_BG)
        self.frame.pack(fill="both",expand=True)
        self.identity=tk.Canvas(self.frame,bg=STARTUP_BG,borderwidth=0,highlightthickness=0,
                                width=400,height=240)
        self.identity.bind("<Configure>",self._queue_redraw)
        controls=tk.Frame(self.frame,bg=STARTUP_BG,padx=22,pady=8)
        controls.pack(fill="x",side="bottom")
        self.stage=tk.StringVar(master=window,value="Preparando ShiftMe…")
        self.status=tk.Label(controls,textvariable=self.stage,bg=STARTUP_BG,
                             fg=STARTUP_TEXT,wraplength=370)
        self.status.pack(pady=(0,5))
        style=ttk.Style(window)
        style.configure("Startup.Horizontal.TProgressbar",background=ACCENT,troughcolor=SURFACE)
        self.progress=ttk.Progressbar(controls,style="Startup.Horizontal.TProgressbar",maximum=100)
        self.progress.pack(fill="x",pady=(0,6))
        self.cancel_button=tk.Button(controls,text="Cancelar",bg=SURFACE,fg=STARTUP_TEXT,
                                     activebackground=SURFACE,activeforeground=ACCENT,
                                     relief="flat",command=self.cancel)
        self.cancel_button.pack()
        # Reserve the progress and cancel row before allocating brand art.
        self.identity.pack(fill="both",expand=True)
        window.protocol("WM_DELETE_WINDOW",self.cancel)
        window.deiconify()
        window.update_idletasks()
        self._draw_brand()
        window.update_idletasks()
        window.attributes("-alpha",1.0)
        window.title(TITLE)

    def _queue_redraw(self,event=None):
        if not self.closed and self._redraw_after is None:
            self._redraw_after=self.window.after_idle(self._draw_brand)

    def _draw_brand(self):
        if self._redraw_after is not None:
            self.window.after_cancel(self._redraw_after)
            self._redraw_after=None
        if self.closed:
            return
        canvas=self.identity
        w,h=canvas.winfo_width(),canvas.winfo_height()
        dpi=canvas.winfo_fpixels("1i")
        key=(w,h,dpi)
        if min(w,h)<2 or key==self._drawn:
            return
        wrap=max(1,min(370,w-44))
        if int(self.status.cget("wraplength"))!=wrap:
            self.status.configure(wraplength=wrap)
        layout=brand_layout(w,h,dpi)
        product,studio=startup_images(layout.side)
        images=[ambient_background(w,h),product,studio]
        photos=[ImageTk.PhotoImage(image,master=self.window) for image in images]
        canvas.delete("all")
        canvas.create_image(0,0,image=photos[0],anchor="nw")
        self.mark=canvas.create_image(layout.product_x,layout.logo_y,image=photos[1])
        self.studio=canvas.create_image(layout.studio_x,layout.logo_y,image=photos[2])
        title_font=("Segoe UI",-max(1,round(20*layout.unit)),"bold")
        credit_font=("Segoe UI",-max(1,round(17*layout.unit)))
        canvas.create_text(layout.product_x,layout.title_y,text="ShiftMe",
                           font=title_font,fill=STARTUP_TEXT)
        canvas.create_text(layout.studio_x,layout.title_y,text="Michel's Lab",
                           font=title_font,fill=STARTUP_TEXT)
        canvas.create_text(layout.studio_x,layout.credit_y,text="Desarrollado por",
                           font=credit_font,fill=STARTUP_MUTED)
        self.photos=photos
        self._drawn=key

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
        if self._redraw_after is not None:
            self.window.after_cancel(self._redraw_after)
            self._redraw_after=None
        self.frame.destroy()
        self.photos.clear()
        self.window.destroy()
