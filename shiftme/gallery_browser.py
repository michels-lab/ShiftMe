"""Searchable collection browser with six genuine phase thumbnails."""
import tkinter as tk
from tkinter import ttk
from .core import PHASES,PHASE_LABELS
from .art import scene,preview_ppm
from .library import preview_bitmap
from .wallpaper_engine import JobSlot
from .dashboard import BG,PANEL,FG,MUTED,ACCENT,COLORS

def matching_themes(themes,query,mode):
    words=query.casefold().split()
    return tuple(t for t in themes if
        all(w in (t.name+" "+t.id).casefold() for w in words)
        and (mode=="Todas" or (mode=="Completas" and t.phase_count==6)
             or (mode=="Históricas" and t.phase_count==4)))

def thumbnails(root,theme,gate):
    result={}
    for phase in PHASES:
        gate.check()
        try:
            raw=scene(phase,220,124) if theme.id=="horizon" else preview_bitmap(root,theme.id,phase)
            result[phase]=preview_ppm(raw,154,87)
        except (OSError,ValueError):
            result[phase]=None
    gate.check()
    return result

class GalleryBrowser:
    def __init__(self,parent,root,themes,selected,active,on_select,on_close):
        self.root,self.themes,self.active=root,tuple(themes),active
        self.on_select,self.on_close=on_select,on_close
        self.job=JobSlot()
        self.pending=None
        self.generation=0
        self.running=0
        self.closing=False
        self.closed=False
        self.after=None
        self.photos={}
        self.visible=()
        self.window=tk.Toplevel(parent)
        self.window.title("Galería de ShiftMe")
        self.window.geometry("850x485")
        self.window.minsize(760,440)
        self.window.configure(bg=BG)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.window.bind("<Escape>",lambda _:self.close())
        body=ttk.Frame(self.window,padding=14)
        body.pack(fill="both",expand=True)
        ttk.Label(body,text="Tu biblioteca de ambientes",font=("Segoe UI",20,"bold")).pack(anchor="w")
        ttk.Label(body,text="Explora las seis fases antes de elegir una colección.",style="Muted.TLabel").pack(anchor="w",pady=(0,10))
        main=ttk.Frame(body)
        main.pack(fill="both",expand=True)
        left=ttk.Frame(main)
        left.pack(side="left",fill="y",padx=(0,12))
        self.query=tk.StringVar(master=self.window)
        self.filter=tk.StringVar(master=self.window,value="Todas")
        ttk.Entry(left,textvariable=self.query,width=24).pack(fill="x")
        ttk.Combobox(left,textvariable=self.filter,state="readonly",width=22,values=("Todas","Completas","Históricas")).pack(fill="x",pady=5)
        self.list=tk.Listbox(left,width=25,height=12,exportselection=False,bg=PANEL,fg=FG,
                             selectbackground=ACCENT,selectforeground=BG,highlightthickness=0,borderwidth=0,
                             font=("Segoe UI",10))
        self.list.pack(fill="both",expand=True)
        self.list.bind("<<ListboxSelect>>",lambda _:self.selection())
        self.count=tk.StringVar(master=self.window)
        ttk.Label(left,textvariable=self.count,style="Muted.TLabel").pack(anchor="w")
        right=ttk.Frame(main)
        right.pack(side="left",fill="both",expand=True)
        self.title=tk.StringVar(master=self.window)
        self.note=tk.StringVar(master=self.window)
        ttk.Label(right,textvariable=self.title,font=("Segoe UI",14,"bold")).pack(anchor="w")
        ttk.Label(right,textvariable=self.note,style="Muted.TLabel").pack(anchor="w")
        grid=ttk.Frame(right)
        grid.pack(fill="both",expand=True,pady=5)
        self.labels={}
        for i,phase in enumerate(PHASES):
            grid.columnconfigure(i%3,weight=1)
            grid.rowconfigure(i//3,weight=1)
            cell=ttk.Frame(grid,style="Card.TFrame",padding=4)
            cell.grid(row=i//3,column=i%3,sticky="nsew",padx=2,pady=2)
            ttk.Label(cell,text=PHASE_LABELS[phase],style="Card.TLabel").pack(anchor="w")
            label=ttk.Label(cell,style="Card.TLabel",text="—",anchor="center")
            label.pack(fill="both",expand=True)
            self.labels[phase]=label
        footer=ttk.Frame(body)
        footer.pack(fill="x",pady=(5,0))
        ttk.Button(footer,text="Cerrar",command=self.close).pack(side="right")
        self.use=ttk.Button(footer,text="Elegir colección",style="Accent.TButton",command=self.choose)
        self.use.pack(side="right",padx=6)
        self.traces=[(v,v.trace_add("write",self.refresh)) for v in (self.query,self.filter)]
        self.refresh(selected=selected)
        self.window.grab_set()

    def refresh(self,*_,selected=None):
        if self.closing:
            return
        previous=self.current()
        selected=selected or (previous.id if previous else None)
        self.visible=matching_themes(self.themes,self.query.get(),self.filter.get())
        self.list.delete(0,"end")
        for theme in self.visible:
            self.list.insert("end",theme.name+("  · Activa" if theme.id==self.active else "")+("  · 4/6" if theme.phase_count==4 else ""))
        self.count.set(f"{len(self.visible)} de {len(self.themes)} colecciones")
        if self.visible:
            index=next((i for i,t in enumerate(self.visible) if t.id==selected),0)
            self.list.selection_set(index)
            self.list.see(index)
        self.selection()

    def current(self):
        selection=self.list.curselection()
        return self.visible[selection[0]] if selection and selection[0]<len(self.visible) else None

    def selection(self):
        if self.closing:
            return
        self.generation+=1
        self.job.cancel()
        self.pending=None
        theme=self.current()
        self.use.configure(state="normal" if theme else "disabled")
        self.title.set(theme.name if theme else "No hay resultados")
        self.note.set(("Colección activa · " if theme.id==self.active else "")+f"{theme.phase_count}/6 imágenes · selección sin activar" if theme else "Prueba otra búsqueda.")
        for label in self.labels.values():
            label.configure(image="",text="Cargando…" if theme else "—")
        self.photos.clear()
        if theme:
            self.pending=(self.generation,theme)
            self.start()

    def start(self):
        if self.closing or self.job.busy or self.pending is None:
            return
        self.running,theme=self.pending
        self.pending=None
        root=self.root
        self.job.submit(lambda gate:thumbnails(root,theme,gate))
        self.arm()

    def arm(self):
        if self.after is None:
            self.after=self.window.after(40,self.poll)

    def poll(self):
        self.after=None
        result=self.job.poll()
        if result is not None and not self.closing and self.running==self.generation and not result.cancelled:
            for phase,label in self.labels.items():
                data=result.value.get(phase) if result.error is None else None
                if data:
                    photo=tk.PhotoImage(master=self.window,data=data,format="PPM")
                    self.photos[phase]=photo
                    label.configure(image=photo,text="")
                else:
                    label.configure(image="",text="Sin imagen")
        if self.closing and not self.job.busy:
            self.finish_close()
            return
        self.start()
        if self.job.busy:
            self.arm()

    def choose(self):
        theme=self.current()
        if not self.closing and theme:
            self.on_select(theme.id)
            self.close()

    def close(self):
        if self.closed:
            return
        self.closing=True
        self.pending=None
        self.job.cancel()
        if self.job.busy:
            self.window.withdraw()
            self.arm()
        else:
            self.finish_close()

    def finish_close(self):
        if self.closed:
            return
        self.closed=True
        if self.after is not None:
            self.window.after_cancel(self.after)
        for var,trace in self.traces:
            var.trace_remove("write",trace)
        self.traces.clear()
        for label in self.labels.values():
            label.configure(image="")
        self.photos.clear()
        self.window.grab_release()
        self.window.destroy()
        callback,self.on_close=self.on_close,None
        self.on_select=None
        self.query=self.filter=self.title=self.note=self.count=None
        if callback:
            callback(self)
