"""Visual six-phase editor. Cancel discards only the in-memory draft."""
import tkinter as tk
from tkinter import ttk,filedialog,simpledialog
from .core import PHASES,PHASE_LABELS
from .theme_draft import ThemeDraft

LABELS=tuple(PHASE_LABELS[p] for p in PHASES)
ERRORS=(ValueError,OSError,RuntimeError,KeyError,TypeError,tk.TclError)

class ThemeEditor:
    def __init__(self,parent,draft,on_save,on_close):
        self.draft,self.on_save,self.on_close=draft,on_save,on_close
        self.closed=False
        self.window=tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title("Colección de ShiftMe")
        self.window.transient(parent)
        self.window.geometry("720x530")
        self.window.minsize(690,510)
        self.window.configure(bg="#151b2c")
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.window.bind("<Escape>",lambda _:self.close())
        body=ttk.Frame(self.window,padding=14)
        body.pack(fill="both",expand=True)
        ttk.Label(body,text="Crea o duplica una colección",font=("Segoe UI",15,"bold")).pack(anchor="w")
        self.name=tk.StringVar(master=self.window,value=draft.name)
        ttk.Label(body,text="Nombre (1–80 caracteres)").pack(anchor="w",pady=(6,0))
        ttk.Entry(body,textvariable=self.name).pack(fill="x")
        grid=ttk.Frame(body)
        grid.pack(fill="both",expand=True,pady=6)
        self.photos={}
        self.labels={}
        self.details={}
        for i,(phase,title) in enumerate(zip(PHASES,LABELS)):
            cell=ttk.Frame(grid,padding=4)
            cell.grid(row=i//3,column=i%3,sticky="nsew",padx=3,pady=3)
            grid.columnconfigure(i%3,weight=1)
            grid.rowconfigure(i//3,weight=1)
            ttk.Label(cell,text=title,font=("Segoe UI",10,"bold")).pack()
            image=ttk.Label(cell,text="Sin imagen")
            image.pack()
            self.labels[phase]=image
            detail=ttk.Label(cell,text="",wraplength=195)
            detail.pack()
            self.details[phase]=detail
            ttk.Button(cell,text="Elegir / cambiar",command=lambda p=phase:self.choose(p)).pack()
        self.status=tk.StringVar(master=self.window,value=("Colección histórica: agrega las dos fases que faltan; los cuatro originales se conservan." if len(draft.images)==4 else "Las imágenes originales no se modifican."))
        ttk.Label(body,textvariable=self.status,wraplength=520).pack(anchor="w")
        actions=ttk.Frame(body)
        actions.pack(fill="x")
        ttk.Button(actions,text="Cancelar",command=self.close).pack(side="right")
        self.save_button=ttk.Button(actions,text="Guardar colección",command=self.save)
        self.save_button.pack(side="right",padx=5)
        self._trace=self.name.trace_add("write",self.changed)
        for phase in PHASES:
            if phase in draft.images:
                self.paint(phase)
        self.changed()
        self.window.deiconify()
        self.window.grab_set()
    def changed(self,*_):
        if self.closed:
            return
        self.draft.name=self.name.get()
        self.save_button.configure(text=f"Guardar colección ({len(self.draft.images)}/6)",state="normal" if self.draft.ready() else "disabled")
    def paint(self,phase):
        item=self.draft.images[phase]
        photo=tk.PhotoImage(master=self.window,data=item.thumbnail,format="PPM")
        self.labels[phase].configure(image=photo,text="")
        self.photos[phase]=photo
        w,h=item.dimensions
        self.details[phase].configure(text=f"{item.label[:28]} · {w}×{h}")
    def choose(self,phase):
        path=filedialog.askopenfilename(parent=self.window,title="Seleccionar imagen",filetypes=[("Imágenes","*.png *.jpg *.jpeg *.bmp")])
        if not path:
            return
        try:
            self.draft.choose(phase,path)
            self.paint(phase)
            self.status.set("Imagen validada. Puedes reemplazarla antes de guardar.")
            self.changed()
        except ERRORS as exc:
            self.status.set("Imagen no aceptada: "+str(exc))
    def save(self):
        if self.closed or not self.draft.ready():
            return
        try:
            self.on_save(self.draft)
        except ERRORS as exc:
            self.status.set("No se guardó la colección: "+str(exc))
            return
        self.close()
    def close(self):
        if self.closed:
            return
        self.closed=True
        for widget in self.labels.values():
            widget.configure(image="")
        self.photos.clear()
        self.labels.clear()
        self.details.clear()
        self.name.trace_remove("write",self._trace)
        self.name=self.status=None
        self.draft=None
        callback,self.on_close=self.on_close,None
        self.on_save=None
        self.window.grab_release()
        self.window.destroy()
        if callback:
            callback(self)


class RecoveryPicker(simpledialog.Dialog):
    """Select a damaged ID explicitly. Never performs a mutation."""
    def __init__(self,parent,ids):
        self.ids=tuple(ids)
        super().__init__(parent,title="Recuperar colección")
    def body(self,master):
        ttk.Label(master,text="Selecciona una colección dañada. Solo se recuperarán originales verificados.",wraplength=370).pack(pady=6)
        self.listbox=tk.Listbox(master,height=min(8,len(self.ids)),width=42,exportselection=False)
        self.listbox.pack(fill="both",expand=True)
        for ident in self.ids:
            self.listbox.insert("end",ident)
        if self.ids:
            self.listbox.selection_set(0)
        return self.listbox
    def validate(self):
        return bool(self.listbox.curselection())
    def apply(self):
        self.result=self.ids[self.listbox.curselection()[0]]
