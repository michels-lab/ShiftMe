"""Explicit Windows selection of complete collections to share."""
import tkinter as tk
from tkinter import ttk


def shareable_themes(themes):
    return tuple(t for t in themes if t.id != "horizon" and t.phase_count == 6)


class SharePicker:
    def __init__(self, parent, themes, selected, *, cancelled=lambda:False):
        self.themes = shareable_themes(themes)
        self.cancelled = cancelled
        self.result = ()
        self.closed = False
        self.after = None
        self.previous_grab = parent.grab_current()
        self.window = tk.Toplevel(parent)
        self.window.title("Compartir lote de colecciones")
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _:self.close())
        body = ttk.Frame(self.window, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body,text="Elige los mundos que quieres compartir",font=("Segoe UI",15,"bold")).pack(anchor="w")
        ttk.Label(body,text="Solo colecciones completas. El ZIP contiene las seis imágenes originales de cada una, sin tus horarios ni automatización.",wraplength=530).pack(anchor="w",pady=(4,10))
        panel=ttk.Frame(body)
        panel.pack(fill="both",expand=True)
        self.list=tk.Listbox(panel,selectmode="extended",exportselection=False,height=12,width=56)
        scroll=ttk.Scrollbar(panel,orient="vertical",command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        self.list.pack(side="left",fill="both",expand=True)
        scroll.pack(side="right",fill="y")
        for i,theme in enumerate(self.themes):
            self.list.insert("end",f"{theme.name} [{theme.id[:8]}]")
            if theme.id==selected:
                self.list.selection_set(i)
                self.list.see(i)
        self.list.bind("<<ListboxSelect>>",lambda _:self.refresh())
        controls=ttk.Frame(body)
        controls.pack(fill="x",pady=(8,0))
        ttk.Button(controls,text="Todos",command=lambda:self.set_all(True)).pack(side="left")
        ttk.Button(controls,text="Ninguno",command=lambda:self.set_all(False)).pack(side="left",padx=5)
        self.count=ttk.Label(controls)
        self.count.pack(side="right")
        footer=ttk.Frame(body)
        footer.pack(fill="x",pady=(10,0))
        ttk.Button(footer,text="Cancelar",command=self.close).pack(side="right")
        self.confirm_button=ttk.Button(footer,text="Continuar",command=self.confirm)
        self.confirm_button.pack(side="right",padx=6)
        self.refresh()
        self.window.grab_set()
        self.list.focus_set()
        self.after=self.window.after(100,self.check_cancel)

    def set_all(self, enabled):
        self.list.selection_clear(0,"end")
        if enabled:
            self.list.selection_set(0,"end")
        self.refresh()

    def refresh(self):
        count=len(self.list.curselection())
        self.count.configure(text=f"{count} de {len(self.themes)} colecciones")
        self.confirm_button.configure(state="normal" if count else "disabled")

    def confirm(self):
        if self.cancelled():
            self.close()
            return
        chosen=tuple(self.themes[i].id for i in self.list.curselection())
        if chosen:
            self.result=chosen
            self.close()

    def check_cancel(self):
        self.after=None
        if self.cancelled():
            self.close()
        elif not self.closed:
            self.after=self.window.after(100,self.check_cancel)

    def close(self):
        if self.closed:
            return
        self.closed=True
        if self.after is not None:
            self.window.after_cancel(self.after)
            self.after=None
        self.window.grab_release()
        self.window.destroy()
        if self.previous_grab is not None and self.previous_grab.winfo_exists():
            self.previous_grab.grab_set()


def ask_share(parent, themes, selected, *, cancelled=lambda:False):
    dialog=SharePicker(parent,themes,selected,cancelled=cancelled)
    parent.wait_window(dialog.window)
    return dialog.result
