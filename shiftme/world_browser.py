"""Read-only browsing of installed collections; one cancellable verifier at a time."""
from tkinter import ttk
import tkinter as tk
from .archive_preview import PreviewJob
from .core import PHASE_LABELS
from .personal_worlds import inspect_included_one
from .visual_theme import BG, SURFACE, TEXT, ACCENT, HOVER, BORDER
from .window_geometry import initial_geometry
from .world_filter import filter_worlds, selection_index


class WorldBrowser:
    def __init__(self,parent,root,rows,on_select,on_close):
        self.root,self.rows=root,tuple(rows)
        self.on_select,self.on_close=on_select,on_close
        self.closed=False
        self.job=None
        self.pending=None
        self.active=None
        self.ready=None
        self.after=None
        self.photos=[]
        self.window=tk.Toplevel(parent)
        self.window.withdraw()
        self._focus_after=None
        self.window.transient(parent)
        self.window.configure(bg=BG)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.window.bind("<Escape>",lambda _:self.close())
        self.window.bind("<Control-Return>",lambda _:self.confirm())
        initial_geometry(self.window,(760,530),(680,480))
        body=ttk.Frame(self.window,padding=12)
        body.pack(fill="both",expand=True)
        ttk.Label(body,text="Mundos incluidos",font=("Segoe UI",19,"bold")).pack(anchor="w")
        ttk.Label(body,text=f"{len(self.rows)} colecciones · seis fases por mundo",style="Muted.TLabel").pack(anchor="w",pady=(0,8))
        content=ttk.Frame(body)
        content.pack(fill="both",expand=True)
        content.columnconfigure(1,weight=1)
        content.rowconfigure(0,weight=1)
        left=ttk.Frame(content,style="Card.TFrame",padding=8)
        left.grid(row=0,column=0,sticky="ns",padx=(0,8))
        self.query=tk.StringVar(master=self.window)
        ttk.Label(left,text="Buscar colección",style="CardTitle.TLabel").pack(anchor="w")
        self.search=ttk.Entry(left,textvariable=self.query,width=23)
        self.search.pack(fill="x",pady=(5,6))
        self.search.bind("<Down>",lambda _:self.move_selection(1))
        self.search.bind("<Up>",lambda _:self.move_selection(-1))
        filter_tools=ttk.Frame(left,style="Card.TFrame")
        filter_tools.pack(fill="x",pady=(0,6))
        self.order=tk.StringVar(master=self.window,value="Catálogo")
        sort=ttk.Combobox(filter_tools,textvariable=self.order,
                          values=("Catálogo","Nombre A–Z"),state="readonly",width=12)
        sort.pack(side="left",fill="x",expand=True)
        sort.bind("<<ComboboxSelected>>",self.filter)
        ttk.Button(filter_tools,text="Limpiar",command=lambda:self.query.set("")).pack(side="right",padx=(4,0))
        self.results=ttk.Label(left,text="",style="CardMuted.TLabel")
        self.results.pack(anchor="w",pady=(0,4))
        list_frame=ttk.Frame(left)
        list_frame.pack(fill="both",expand=True)
        self.list=tk.Listbox(list_frame,width=24,exportselection=False,bg=SURFACE,fg=TEXT,
                            selectbackground=HOVER,selectforeground=ACCENT,highlightthickness=1,
                            highlightbackground=BORDER,relief="flat",font=("Segoe UI",10),activestyle="none")
        scrollbar=ttk.Scrollbar(list_frame,command=self.list.yview)
        self.list.configure(yscrollcommand=scrollbar.set)
        self.list.pack(side="left",fill="both",expand=True)
        scrollbar.pack(side="right",fill="y")
        self.list.bind("<<ListboxSelect>>",self.change)
        self.trace=self.query.trace_add("write",self.filter)
        right=ttk.Frame(content,style="Card.TFrame",padding=8)
        right.grid(row=0,column=1,sticky="nsew")
        self.title=ttk.Label(right,text="",style="CardTitle.TLabel")
        self.title.pack(anchor="w")
        self.info=ttk.Label(right,text="",style="CardMuted.TLabel",wraplength=420)
        self.info.pack(anchor="w",pady=(3,7))
        tiles=ttk.Frame(right,style="Surface.TFrame")
        tiles.pack(fill="both",expand=True)
        self.labels=[]
        self.dimensions=[]
        for i,(phase,label) in enumerate(PHASE_LABELS.items()):
            tile=ttk.Frame(tiles,style="Surface.TFrame",padding=3)
            tile.grid(row=i//3,column=i%3,sticky="nsew")
            tiles.columnconfigure(i%3,weight=1,uniform="tile")
            tiles.rowconfigure(i//3,weight=1)
            ttk.Label(tile,text=label,style="CardMuted.TLabel").pack(anchor="w")
            photo=ttk.Label(tile,style="Preview.TLabel",anchor="center")
            photo.pack(fill="both",expand=True)
            self.labels.append(photo)
            dim=ttk.Label(tile,style="CardMuted.TLabel",font=("Segoe UI",9))
            dim.pack(anchor="w")
            self.dimensions.append(dim)
        footer=ttk.Frame(body)
        footer.pack(fill="x",pady=(8,0))
        ttk.Button(footer,text="Cerrar",command=self.close).pack(side="right")
        self.confirm_button=ttk.Button(footer,text="Elegir colección",style="Accent.TButton",
                                      command=self.confirm,state="disabled")
        self.confirm_button.pack(side="right",padx=(0,8))
        ttk.Label(footer,text="No cambia el fondo ni el horario.",style="Muted.TLabel").pack(side="left")
        self.filter()
        # Publish a fully constructed native toplevel; forcing keyboard focus
        # before Tk maps an owned window is a no-op on some Windows desktops.
        self.window.bind("<Map>",self._on_map,add="+")
        self.present()
        self.window.update_idletasks()
        self._focus_search()
        self.window.title("Mundos incluidos")

    def _on_map(self,event):
        if event.widget is self.window:
            self._queue_focus()

    def _queue_focus(self):
        if not self.closed and self._focus_after is None:
            self._focus_after=self.window.after_idle(self._focus_search)

    def _focus_search(self):
        if self._focus_after is not None:
            self.window.after_cancel(self._focus_after)
            self._focus_after=None
        if not self.closed and self.window.winfo_viewable():
            self.window.lift()
            self.search.focus_force()

    def present(self):
        """Called by explicit user open/reopen, not periodic background work."""
        if self.closed:return
        self.window.deiconify()
        self.window.lift()
        self._queue_focus()

    def clear(self):
        self.ready=None
        self.confirm_button.configure(state="disabled")
        for label,dim in zip(self.labels,self.dimensions):
            label.configure(image="",text="")
            dim.configure(text="")
        self.photos.clear()

    def filter(self,*_):
        if self.closed:return
        selected=self.pending or self.ready or self.active
        self.visible=filter_worlds(self.rows,self.query.get(),self.order.get()=="Nombre A–Z")
        self.results.configure(text=f"{len(self.visible)} de {len(self.rows)} colecciones")
        self.list.delete(0,"end")
        for row in self.visible:self.list.insert("end",row["name"])
        if not self.visible:
            self.clear()
            self.pending=None
            if self.job:self.job.cancel()
            self.title.configure(text="Sin resultados")
            self.info.configure(text="Prueba otro nombre.")
            return
        index=selection_index(self.visible,selected)
        self.list.selection_set(index)
        self.list.see(index)
        self.change()

    def move_selection(self,delta):
        if self.closed or not self.visible:return "break"
        selection=self.list.curselection()
        index=max(0,min(len(self.visible)-1,(selection[0] if selection else 0)+delta))
        self.list.selection_clear(0,"end")
        self.list.selection_set(index)
        self.list.activate(index)
        self.list.see(index)
        self.change()
        return "break"

    def change(self,event=None):
        selection=self.list.curselection()
        if self.closed or not selection:return
        row=self.visible[selection[0]]
        filename=row["file"]
        if self.ready==filename or self.pending==filename or (self.active==filename and self.job and not self.job.cancelling):return
        self.clear()
        self.title.configure(text=row["name"])
        self.info.configure(text="Verificando originales…")
        self.pending=filename
        if self.job:self.job.cancel()
        else:self.start()

    def start(self):
        if self.closed or self.pending is None:return
        filename=self.active=self.pending
        self.pending=None
        root=self.root
        self.job=PreviewJob(lambda progress:inspect_included_one(filename,root,progress=progress).previews[0])
        self.job.start()
        self.after=self.window.after(50,self.poll)

    def poll(self):
        self.after=None
        if self.closed:return
        terminal=self.job.poll()
        if terminal is None:
            label,done,total,_=self.job.snapshot()
            if not self.job.cancelling:self.info.configure(text=f"{label} · {done}/{total}")
            self.after=self.window.after(50,self.poll)
            return
        filename=self.active
        cancelled=self.job.cancelling
        self.job=None
        self.active=None
        if self.pending is not None:
            self.start()
            return
        if cancelled:return
        success,preview=terminal
        if not success:
            self.info.configure(text="No se pudo verificar: "+str(preview)[:160])
            return
        # Fit six verified thumbnails to the actual card; originals remain intact.
        from PIL import Image,ImageTk
        from io import BytesIO
        for target,dim,phase in zip(self.labels,self.dimensions,preview.phases):
            with Image.open(BytesIO(phase.thumbnail)) as image:
                image.thumbnail((132,76),Image.Resampling.LANCZOS)
                photo=ImageTk.PhotoImage(image,master=self.window)
            self.photos.append(photo)
            target.configure(image=photo)
            dim.configure(text=f"{phase.dimensions[0]} × {phase.dimensions[1]}")
        self.ready=filename
        self.info.configure(text=f"6 imágenes verificadas · {preview.original_bytes/1048576:.1f} MiB")
        self.confirm_button.configure(state="normal")

    def confirm(self):
        if self.closed or self.ready is None:return
        filename=self.ready
        self.close()
        self.on_select(filename)

    def close(self):
        if self.closed:return
        self.closed=True
        if self._focus_after is not None:
            self.window.after_cancel(self._focus_after)
            self._focus_after=None
        if self.after is not None:self.window.after_cancel(self.after)
        if self.job:self.job.cancel()
        self.job=None
        self.clear()
        self.query.trace_remove("write",self.trace)
        self.window.destroy()
        self.query=None
        self.order=None
        self.on_close(self)
