"""Visual six-phase editor. Cancel discards only the in-memory draft."""
import tkinter as tk
from tkinter import ttk,filedialog,simpledialog,messagebox
from pathlib import Path
from .archive_preview import PreviewCancelled
from .core import PHASES,PHASE_LABELS
from .theme_draft import ThemeDraft
from .dashboard import BG,PANEL,ACCENT
from .starter_collections import available_templates,starter_draft

LABELS=tuple(PHASE_LABELS[p] for p in PHASES)
ERRORS=(ValueError,OSError,RuntimeError,KeyError,TypeError,tk.TclError)

class ThemeEditor:
    def __init__(self,parent,draft,on_save,on_close,read_batch=None,read_template=None):
        self.draft,self.on_save,self.on_close=draft,on_save,on_close
        self.closed=False
        self.read_batch=read_batch or ThemeDraft.read_batch
        self.read_template=read_template or starter_draft
        self.catalog_error=None
        try:
            self.templates=available_templates()
        except (OSError,ValueError,TypeError,KeyError) as exc:
            self.templates={}
            self.catalog_error=str(exc)
        self.busy=False
        self.saving=False
        self.selected=PHASES[0]
        self.swap_source=None
        self.undo_item=None
        self.window=tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title("Colección de ShiftMe")
        self.window.transient(parent)
        self.window.geometry("810x640")
        self.window.minsize(690,590)
        self.window.configure(bg=BG)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.window.bind("<Escape>",lambda _:self.close())
        body=ttk.Frame(self.window,padding=14)
        body.pack(fill="both",expand=True)
        ttk.Label(body,text="Diseña tu día",font=("Segoe UI",20,"bold")).pack(anchor="w")
        ttk.Label(body,text="Seis imágenes, seis momentos. Selecciona una tarjeta para organizar sus fases.",style="Muted.TLabel").pack(anchor="w")
        self.name=tk.StringVar(master=self.window,value=draft.name)
        ttk.Label(body,text="Nombre (1–80 caracteres)").pack(anchor="w",pady=(6,0))
        ttk.Entry(body,textvariable=self.name).pack(fill="x")
        batch=ttk.Frame(body)
        batch.pack(fill="x",pady=(3,0))
        self.batch_button=ttk.Button(batch,text="Cargar varias imágenes",command=self.choose_batch)
        self.batch_button.pack(side="left")
        self.reorder_button=ttk.Button(batch,text="Reordenar / quitar",command=self.reorder)
        self.reorder_button.pack(side="left",padx=5)
        self.undo_button=ttk.Button(batch,text="Deshacer orden",command=self.undo,state="disabled")
        self.undo_button.pack(side="left")
        self.template_button=ttk.Button(batch,text="Colecciones oficiales" if self.templates else "Sin colecciones oficiales",command=self.choose_template,style="Accent.TButton")
        self.template_button.pack(side="left",padx=5)
        self.completion=tk.StringVar(master=self.window)
        ttk.Label(batch,textvariable=self.completion,font=("Segoe UI",10,"bold")).pack(side="right")
        self.progress=ttk.Progressbar(body,maximum=6,mode="determinate")
        self.progress.pack(fill="x",pady=(5,0))
        # The expanding image grid is packed last. Header and footer are
        # fixed chrome; the layout must never sacrifice the Save action.
        grid=ttk.Frame(body)
        self.photos={}
        self.labels={}
        self.details={}
        self.tiles={}
        self.select_buttons={}
        self.load_buttons={}
        self.image_area={}
        for i,(phase,title) in enumerate(zip(PHASES,LABELS)):
            tile=ttk.Frame(grid,style="Tile.TFrame",padding=2)
            tile.grid(row=i//3,column=i%3,sticky="nsew",padx=3,pady=3)
            self.tiles[phase]=tile
            grid.columnconfigure(i%3,weight=1,uniform="phase")
            grid.rowconfigure(i//3,weight=1,uniform="phase")
            cell=ttk.Frame(tile,style="Card.TFrame",padding=3)
            cell.pack(fill="both",expand=True)
            select=ttk.Button(cell,text=f"{i+1:02d}  {title}",style="Phase.TButton",
                              command=lambda p=phase:self.select(p))
            select.pack(fill="x")
            self.select_buttons[phase]=select
            area=ttk.Frame(cell,style="Card.TFrame",width=184,height=103)
            area.pack(fill="x",pady=2)
            area.pack_propagate(False)
            image=ttk.Label(area,text="+ Añadir imagen",style="Card.TLabel",anchor="center")
            image.pack(fill="both",expand=True)
            image.bind("<Button-1>",lambda _,p=phase:self.select(p))
            image.bind("<Double-Button-1>",lambda _,p=phase:self.choose(p))
            self.labels[phase]=image
            self.image_area[phase]=area
            detail=ttk.Label(cell,text="Falta una imagen",style="CardMuted.TLabel",anchor="center")
            detail.pack(fill="x")
            self.details[phase]=detail
            load=ttk.Button(cell,text="Elegir / cambiar",style="Tiny.TButton",command=lambda p=phase:self.choose(p))
            load.pack(fill="x")
            self.load_buttons[phase]=load
        quick=ttk.Frame(body)
        self.selection_label=tk.StringVar(master=self.window)
        ttk.Label(quick,textvariable=self.selection_label,style="Muted.TLabel").pack(side="left")
        self.remove_button=ttk.Button(quick,text="Quitar imagen",command=self.remove_selected,style="Tiny.TButton")
        self.remove_button.pack(side="right")
        self.swap_button=ttk.Button(quick,text="Intercambiar fase",command=self.begin_swap,style="Tiny.TButton")
        self.swap_button.pack(side="right",padx=5)
        self.status=tk.StringVar(master=self.window,value=("Colección histórica: agrega las dos fases que faltan; los cuatro originales se conservan." if len(draft.images)==4 else "Las imágenes originales no se modifican."))
        status_label=ttk.Label(body,textvariable=self.status,wraplength=620)
        actions=ttk.Frame(body)
        actions.pack(side="bottom",fill="x")
        status_label.pack(side="bottom",fill="x",pady=(2,3))
        quick.pack(side="bottom",fill="x")
        grid.pack(fill="both",expand=True,pady=(5,3))
        ttk.Button(actions,text="Cancelar",command=self.close).pack(side="right")
        self.save_button=ttk.Button(actions,text="Guardar colección",command=self.save,style="Accent.TButton")
        self.save_button.pack(side="right",padx=5)
        self._trace=self.name.trace_add("write",self.changed)
        for phase in PHASES:
            if phase in draft.images:
                self.paint(phase)
        self.changed()
        # Respect native font/DPI requirements rather than relying on a
        # hard-coded height. All six cards and the bottom controls fit.
        self.window.update_idletasks()
        minimum=(max(690,body.winfo_reqwidth()),max(590,body.winfo_reqheight()))
        self.window.minsize(*minimum)
        self.window.geometry(f"{max(810,minimum[0])}x{max(640,minimum[1])}")
        self.window.deiconify()
        self.window.grab_set()
    def changed(self,*_):
        if self.closed:
            return
        self.draft.name=self.name.get()
        count=len(self.draft.images)
        self.completion.set(f"{count}/6 · "+("Completa" if count==6 else f"Faltan {6-count}"))
        self.progress.configure(value=count)
        self.save_button.configure(text=f"Guardar colección ({count}/6)",state="normal" if self.draft.ready() and not self.busy else "disabled")
        for p in PHASES:
            self.tiles[p].configure(style="SelectedTile.TFrame" if p==self.selected else "Tile.TFrame")
            self.select_buttons[p].configure(style="SelectedPhase.TButton" if p==self.selected else "Phase.TButton",
                                             state="disabled" if self.busy else "normal")
            self.load_buttons[p].configure(state="disabled" if self.busy else "normal")
        self.selection_label.set(("Intercambiar "+PHASE_LABELS[self.swap_source]+" con…") if self.swap_source else "Fase: "+PHASE_LABELS[self.selected])
        self.swap_button.configure(text="Cancelar intercambio" if self.swap_source else "Intercambiar fase",
                                   state="disabled" if self.busy else "normal")
        self.remove_button.configure(state="normal" if self.selected in self.draft.images and not self.busy else "disabled")
        self.undo_button.configure(state="normal" if self.undo_item is not None and not self.busy else "disabled")
        self.template_button.configure(state="disabled" if self.busy or not self.templates else "normal")

    def choose_template(self):
        if self.closed or self.busy or not self.templates:
            return
        template=TemplatePicker(self.window,self.templates).result
        if template:
            self.use_template(template)

    def use_template(self,template):
        if self.closed or self.busy:
            return
        if self.draft.images and not messagebox.askyesno("Cambiar borrador",
                "¿Sustituir las imágenes del borrador por esta plantilla? No se cambia la biblioteca.",parent=self.window):
            return
        self.busy=True
        self.changed()
        try:
            draft=self.read_template(template)
            if draft is None or self.closed:
                return
            if not draft.ready():
                raise ValueError("La plantilla debe contener seis imágenes.")
            self.draft=draft
            self.undo_item=None
            self.swap_source=None
            self.name.set(draft.name)
            for phase in PHASES:
                self.paint(phase)
            self.status.set("Plantilla lista. Personaliza cualquier imagen o guarda las seis.")
        except PreviewCancelled:
            if not self.closed:
                self.status.set("Plantilla cancelada; borrador intacto.")
        except ERRORS as exc:
            if not self.closed:
                self.status.set("No se pudo cargar la plantilla: "+str(exc))
        finally:
            self.busy=False
            if not self.closed:
                self.changed()

    def select(self,phase):
        if self.closed or self.busy or phase not in PHASES:
            return
        source=self.swap_source
        self.swap_source=None
        self.selected=phase
        if source and source!=phase:
            try:
                before=dict(self.draft.images)
                self.draft.swap(source,phase)
                self.undo_item=before
                self.paint(source)
                self.paint(phase)
                self.status.set("Fases intercambiadas. Puedes deshacer antes de guardar.")
            except ERRORS as exc:
                self.status.set(str(exc))
        self.changed()

    def begin_swap(self):
        if self.closed or self.busy:
            return
        self.swap_source=None if self.swap_source else self.selected
        self.changed()

    def remove_selected(self):
        if self.closed or self.busy or self.selected not in self.draft.images:
            return
        self.undo_item=dict(self.draft.images)
        self.draft.clear(self.selected)
        self.swap_source=None
        self.paint(self.selected)
        self.status.set("Imagen retirada del borrador. Puedes deshacer.")
        self.changed()

    def undo(self):
        if self.closed or self.busy or self.undo_item is None:
            return
        self.draft.images=self.undo_item
        self.undo_item=None
        self.swap_source=None
        for phase in PHASES:
            self.paint(phase)
        self.status.set("Orden anterior restaurado.")
        self.changed()
    def paint(self,phase):
        item=self.draft.images.get(phase)
        if item is None:
            self.labels[phase].configure(image="",text="+ Añadir imagen")
            self.photos.pop(phase,None)
            self.details[phase].configure(text="Falta una imagen")
            return
        photo=tk.PhotoImage(master=self.window,data=item.thumbnail,format="PPM")
        self.labels[phase].configure(image=photo,text="")
        self.photos[phase]=photo
        w,h=item.dimensions
        self.details[phase].configure(text=f"{item.label[:14]} · {w}×{h}")
    def choose(self,phase):
        if self.closed or self.busy:
            return
        self.swap_source=None
        self.selected=phase
        self.changed()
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
            self.undo_item=None
            self.swap_source=None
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
            before=dict(self.draft.images)
            if result[0]=="clear":
                self.draft.clear(result[1])
            else:
                self.draft.swap(result[1],result[2])
            self.undo_item=before
            self.swap_source=None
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
        self.name=self.status=self.completion=self.selection_label=None
        self.undo_item=None
        self.draft=None
        callback,self.on_close=self.on_close,None
        self.on_save=None
        self.read_batch=self.read_template=None
        self.window.grab_release()
        self.window.destroy()
        if callback:
            callback(self)


class TemplatePicker(simpledialog.Dialog):
    def __init__(self,parent,templates):
        self.templates=templates
        super().__init__(parent,title="Colecciones oficiales")

    def body(self,master):
        ttk.Label(master,text="Elige un ambiente",font=("Segoe UI",14,"bold")).pack(anchor="w")
        ttk.Label(master,text="Cada colección contiene seis imágenes originales de alta resolución, sin generar sustitutos.",wraplength=390).pack(anchor="w",pady=5)
        self.choice=tk.StringVar(master=master,value=next(iter(self.templates)))
        for key,(name,description) in self.templates.items():
            ttk.Radiobutton(master,text=name,variable=self.choice,value=key).pack(anchor="w",pady=(5,0))
            ttk.Label(master,text=description,style="Muted.TLabel").pack(anchor="w",padx=20)
        return master

    def apply(self):
        self.result=self.choice.get()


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
        ttk.Button(master,text="Proponer orden de las seis fases",command=self.propose_order).grid(
            row=len(self.paths)+1,column=0,columnspan=2,sticky="w",pady=5)
        return master

    def propose_order(self):
        # This is an explicit suggestion only; Validate still requires consent
        # for replacing occupied phases and never writes a collection.
        free=[p for p in PHASES if p not in self.existing]
        order=free+[p for p in PHASES if p in self.existing]
        for var,phase in zip(self.vars,order):
            var.set(PHASE_LABELS[phase]+(" (ocupada)" if phase in self.existing else ""))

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
