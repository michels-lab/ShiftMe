"""Visual six-phase editor. Cancel discards only the in-memory draft."""
import tkinter as tk
from tkinter import ttk,filedialog,simpledialog,messagebox
from pathlib import Path
from .archive_preview import PreviewCancelled
from .core import PHASES,PHASE_LABELS
from .theme_draft import ThemeDraft

LABELS=tuple(PHASE_LABELS[p] for p in PHASES)
ERRORS=(ValueError,OSError,RuntimeError,KeyError,TypeError,tk.TclError)

class ThemeEditor:
    def __init__(self,parent,draft,on_save,on_close,read_batch=None):
        self.draft,self.on_save,self.on_close=draft,on_save,on_close
        self.closed=False
        self.read_batch=read_batch or ThemeDraft.read_batch
        self.busy=False
        self.saving=False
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
        batch=ttk.Frame(body)
        batch.pack(fill="x",pady=(3,0))
        self.batch_button=ttk.Button(batch,text="Cargar varias imágenes",command=self.choose_batch)
        self.batch_button.pack(side="left")
        self.reorder_button=ttk.Button(batch,text="Reordenar / quitar",command=self.reorder)
        self.reorder_button.pack(side="left",padx=5)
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
        self.save_button.configure(text=f"Guardar colección ({len(self.draft.images)}/6)",state="normal" if self.draft.ready() and not self.busy else "disabled")
    def paint(self,phase):
        item=self.draft.images.get(phase)
        if item is None:
            self.labels[phase].configure(image="",text="Sin imagen")
            self.photos.pop(phase,None)
            self.details[phase].configure(text="")
            return
        photo=tk.PhotoImage(master=self.window,data=item.thumbnail,format="PPM")
        self.labels[phase].configure(image=photo,text="")
        self.photos[phase]=photo
        w,h=item.dimensions
        self.details[phase].configure(text=f"{item.label[:28]} · {w}×{h}")
    def choose(self,phase):
        if self.closed or self.busy:
            return
        path=filedialog.askopenfilename(parent=self.window,title="Seleccionar imagen",filetypes=[("Imágenes","*.png *.jpg *.jpeg *.bmp")])
        if path:
            self.load_assignment({phase:path})
    def choose_batch(self):
        if self.busy:
            return
        paths=filedialog.askopenfilenames(parent=self.window,title="Seleccionar imágenes",filetypes=[("Imágenes","*.png *.jpg *.jpeg *.bmp")])
        if not paths:
            return
        if len(paths)>6 or len(set(paths))!=len(paths):
            self.status.set("Selecciona entre una y seis imágenes distintas.")
            return
        assignment=BatchAssignment(self.window,paths,self.draft.images).result
        if assignment:
            self.load_assignment(assignment)

    def load_assignment(self,assignment):
        if self.closed or self.busy:
            return
        self.busy=True
        self.changed()
        try:
            items=self.read_batch(assignment)
            if items is None or self.closed:
                return
            self.draft.apply_batch(items)
            for phase in items:
                self.paint(phase)
            self.status.set(f"{len(items)} imagen(es) validada(s). Revisa la asignación antes de guardar.")
        except PreviewCancelled:
            if not self.closed: self.status.set("Importación cancelada; borrador intacto.")
        except ERRORS as exc:
            if not self.closed: self.status.set("No se cambiaron las imágenes: "+str(exc))
        finally:
            self.busy=False
            if not self.closed: self.changed()

    def reorder(self):
        if self.busy:
            return
        result=Reorder(self.window,self.draft.images).result
        if not result:
            return
        try:
            if result[0]=="clear":
                self.draft.clear(result[1])
            else:
                self.draft.swap(result[1],result[2])
            for phase in PHASES:
                self.paint(phase)
            self.status.set("Borrador actualizado; las colecciones guardadas no cambiaron.")
            self.changed()
        except ERRORS as exc:
            self.status.set(str(exc))

    def save(self):
        if self.closed or self.busy or not self.draft.ready():
            return
        self.busy=self.saving=True
        self.changed()
        try:
            self.on_save(self.draft)
        except ERRORS as exc:
            self.status.set("No se guardó la colección: "+str(exc))
            return
        finally:
            self.saving=self.busy=False
            if not self.closed:
                self.changed()
        self.close()
    def close(self):
        if self.closed or self.saving:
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
        self.read_batch=None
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

class BatchAssignment(simpledialog.Dialog):
    """Explicit user-reviewed mapping; never infer phase from filename order."""
    def __init__(self,parent,paths,existing):
        self.paths=tuple(paths)
        self.existing=set(existing)
        super().__init__(parent,title="Asignar imágenes a fases")

    def body(self,master):
        ttk.Label(master,text="Elige una fase distinta para cada archivo. Las fases existentes solo cambian si las eliges.",wraplength=470).grid(row=0,column=0,columnspan=2,sticky="w",pady=5)
        self.vars=[]
        for i,path in enumerate(self.paths,1):
            ttk.Label(master,text=Path(path).name,wraplength=285).grid(row=i,column=0,sticky="w",padx=4,pady=3)
            var=tk.StringVar(master=master,value="")
            values=[PHASE_LABELS[p]+(" (ocupada)" if p in self.existing else "") for p in PHASES]
            ttk.Combobox(master,textvariable=var,values=values,state="readonly",width=20).grid(row=i,column=1,sticky="ew",padx=4)
            self.vars.append(var)
        return master

    def validate(self):
        choices=[v.get().split(" (ocupada)")[0] for v in self.vars]
        if any(x not in LABELS for x in choices) or len(set(choices))!=len(choices):
            messagebox.showwarning("Asignación","Selecciona una fase diferente para cada archivo.",parent=self)
            return False
        self.mapping={PHASES[LABELS.index(label)]:path for label,path in zip(choices,self.paths)}
        if set(self.mapping)&self.existing:
            return messagebox.askyesno("Reemplazar borrador","¿Reemplazar las fases ocupadas seleccionadas? No se modifica ninguna colección guardada.",parent=self)
        return True

    def apply(self):
        self.result=self.mapping


class Reorder(simpledialog.Dialog):
    def __init__(self,parent,images):
        self.images=set(images)
        super().__init__(parent,title="Reordenar fases del borrador")

    def body(self,master):
        ttk.Label(master,text="Intercambia dos fases (incluso una vacía) o quita una imagen del borrador.",wraplength=380).pack(anchor="w",pady=5)
        self.action=tk.StringVar(master=master,value="swap")
        ttk.Radiobutton(master,text="Intercambiar",variable=self.action,value="swap").pack(anchor="w")
        ttk.Radiobutton(master,text="Quitar primera fase",variable=self.action,value="clear").pack(anchor="w")
        self.first=tk.StringVar(master=master,value="")
        self.second=tk.StringVar(master=master,value="")
        for label,var in (("Primera fase",self.first),("Segunda fase",self.second)):
            ttk.Label(master,text=label).pack(anchor="w")
            ttk.Combobox(master,textvariable=var,state="readonly",values=LABELS,width=25).pack(fill="x",pady=3)
        return master

    def validate(self):
        a,b=self.first.get(),self.second.get()
        if a not in LABELS or (self.action.get()=="swap" and (b not in LABELS or a==b)):
            messagebox.showwarning("Fases","Selecciona las fases necesarias.",parent=self)
            return False
        self.selection=(self.action.get(),PHASES[LABELS.index(a)],PHASES[LABELS.index(b)] if b in LABELS else None)
        return True

    def apply(self):
        self.result=self.selection
