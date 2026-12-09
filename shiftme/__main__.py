"""Opt-in Windows desktop scheduler and theme preview."""
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from . import __version__
from .core import (PHASES, Schedule, Settings, Controller, data_root,
                   load_settings, save_settings, theme_path, import_theme, read_bmp, atomic_bytes)
from .art import scene, preview_ppm
from .windows import apply_wallpaper

LABELS = dict(zip(PHASES, ("Amanecer", "Día", "Atardecer", "Noche")))

class App:
    def __init__(self, window, root, adapter=apply_wallpaper, start_timer=True):
        self.window, self.root = window, Path(root)
        self.settings = load_settings(self.root)
        self.controller = Controller(adapter, self.resolve)
        self.window.title("ShiftMe")
        self.window.geometry("760x690")
        self.window.minsize(620, 600)
        self.window.configure(bg="#151b2c")
        style = ttk.Style(window)
        style.theme_use("clam")
        style.configure("TFrame", background="#151b2c")
        style.configure("TLabel", background="#151b2c", foreground="#eef0f7")
        style.configure("TCheckbutton", background="#151b2c", foreground="#eef0f7")
        style.configure("TButton", padding=7)
        panel = ttk.Frame(window, padding=18)
        panel.pack(fill="both", expand=True)
        header = ttk.Frame(panel)
        header.pack(fill="x")
        ttk.Label(header, text="ShiftMe", font=("Segoe UI", 24, "bold")).pack(side="left")
        ttk.Button(header, text="Acerca de", command=self.about).pack(side="right")
        ttk.Label(panel, text="Your day. Your atmosphere.").pack(anchor="w")
        self.preview = ttk.Label(panel)
        self.preview.pack(pady=8)
        self.preview_phase = tk.StringVar(value=LABELS[self.settings.schedule.phase(datetime.now())])
        select = ttk.Combobox(panel, textvariable=self.preview_phase, state="readonly", values=list(LABELS.values()))
        select.pack(anchor="w")
        select.bind("<<ComboboxSelected>>", lambda _: self.show_preview())
        times = ttk.Frame(panel)
        times.pack(fill="x", pady=8)
        self.timevars = []
        for i, phase in enumerate(PHASES):
            ttk.Label(times,text=LABELS[phase]).grid(row=0,column=i, sticky="w")
            var = tk.StringVar(value=self.settings.schedule.times[i])
            self.timevars.append(var)
            ttk.Entry(times,textvariable=var,width=9).grid(row=1,column=i,sticky="w",padx=(0,12))
        self.enabled = tk.BooleanVar(value=self.settings.automatic)
        ttk.Checkbutton(panel,text="Cambio automático mientras ShiftMe está abierto",variable=self.enabled).pack(anchor="w")
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x",pady=9)
        for title, cmd in (("Guardar", self.save), ("Aplicar ahora", self.apply), ("Importar tema BMP", self.import_custom), ("Tema original", self.reset_theme)):
            ttk.Button(buttons,text=title,command=cmd).pack(side="left",padx=(0,5))
        self.status = tk.StringVar(value="Sin cambios automáticos hasta activar y guardar.")
        ttk.Label(panel,textvariable=self.status,wraplength=580).pack(anchor="w")
        self.show_preview()
        if start_timer:
            self.tick()

    def resolve(self, theme, phase):
        if theme == "horizon":
            path = self.root / "generated" / (phase + ".bmp")
            if not path.exists():
                atomic_bytes(path, scene(phase))
            return path
        return theme_path(self.root, theme, phase)

    def show_preview(self):
        try:
            phase = next(k for k,v in LABELS.items() if v == self.preview_phase.get())
            data = read_bmp(self.resolve(self.settings.theme,phase))
            self.photo = tk.PhotoImage(data=preview_ppm(data,560,315),format="PPM")
            self.preview.configure(image=self.photo)
        except (OSError, ValueError, tk.TclError) as exc:
            self.status.set("Vista previa no disponible: " + str(exc))

    def proposed(self, theme=None):
        return Settings(Schedule(tuple(v.get() for v in self.timevars)), theme or self.settings.theme, self.enabled.get())

    def save(self):
        try:
            new = self.proposed()
            save_settings(self.root,new)
            self.settings = new
            self.status.set("Preferencias guardadas.")
            return True
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("ShiftMe",str(exc))
            return False

    def apply(self):
        if self.save():
            try:
                self.controller.tick(self.settings, force=True)
                self.status.set("Fondo actual aplicado.")
            except (OSError, ValueError, RuntimeError) as exc:
                self.status.set("No se pudo aplicar: " + str(exc))

    def import_custom(self):
        sources = {}
        for phase in PHASES:
            path = filedialog.askopenfilename(title=LABELS[phase],filetypes=[("BMP","*.bmp")])
            if not path:
                return
            sources[phase] = path
        try:
            self.proposed()
            identifier = import_theme(self.root,sources)
            new = self.proposed(identifier)
            save_settings(self.root,new)
            self.settings = new
            self.show_preview()
            self.status.set("Tema importado.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("ShiftMe",str(exc))

    def reset_theme(self):
        try:
            new = self.proposed("horizon")
            save_settings(self.root,new)
            self.settings = new
            self.show_preview()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("ShiftMe",str(exc))

    def tick(self):
        try:
            if self.controller.tick(self.settings):
                self.status.set("Fondo actualizado: " + LABELS[self.settings.schedule.phase(datetime.now())])
        except (OSError, ValueError, RuntimeError) as exc:
            self.status.set("Cambio pendiente: " + str(exc))
        finally:
            self.window.after(30000,self.tick)

    def about(self):
        messagebox.showinfo("Acerca de ShiftMe", "ShiftMe " + __version__ + "\nMichel's Lab\nTOOLS WITH IDENTITY.\nIdentidad visual definitiva pendiente.")

def main():
    window = tk.Tk()
    try:
        App(window,data_root())
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        messagebox.showerror("ShiftMe — inicio", "No se modificaron las preferencias.\n" + str(exc))
        window.destroy()
        return
    window.mainloop()

if __name__ == "__main__":
    main()
