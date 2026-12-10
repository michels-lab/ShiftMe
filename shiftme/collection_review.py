"""Native six-frame confirmation; only a confirmed selection is imported."""
import tkinter as tk
from tkinter import ttk
from .core import PHASE_LABELS


class CollectionReview:
    def __init__(self, parent, preview, *, cancelled=lambda: False):
        self.result = False
        self.closed = False
        self.cancelled = cancelled
        self.photos = []
        self.after = None
        self.previous_grab = parent.grab_current()
        self.window = tk.Toplevel(parent)
        self.window.title("Agregar colección a ShiftMe")
        self.window.transient(parent)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _: self.close())
        body = ttk.Frame(self.window, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=preview.name, font=("Segoe UI", 17, "bold"), wraplength=620).pack(anchor="w")
        ttk.Label(body, text=f"6 imágenes verificadas · {preview.original_bytes / 1048576:.1f} MiB",
                  wraplength=620).pack(anchor="w", pady=(2, 8))
        grid = ttk.Frame(body)
        grid.pack(fill="both", expand=True)
        self.labels = []
        for index, frame in enumerate(preview.phases):
            tile = ttk.Frame(grid, padding=4)
            tile.grid(row=index // 3, column=index % 3, sticky="nsew", padx=3, pady=3)
            grid.columnconfigure(index % 3, weight=1)
            ttk.Label(tile, text=PHASE_LABELS[frame.phase]).pack(anchor="w")
            photo = tk.PhotoImage(master=self.window, data=frame.thumbnail, format="PPM")
            self.photos.append(photo)
            label = ttk.Label(tile, image=photo, anchor="center")
            label.pack(fill="both", expand=True)
            self.labels.append(label)
            w, h = frame.dimensions
            ttk.Label(tile, text=f"{w} × {h}").pack(anchor="w")
        ttk.Label(body, text="Solo se agrega a tu biblioteca. No cambia el fondo activo, los horarios ni la automatización.",
                  wraplength=620).pack(anchor="w", pady=(8, 10))
        footer = ttk.Frame(body)
        footer.pack(fill="x")
        ttk.Button(footer, text="Cancelar", command=self.close).pack(side="right")
        self.confirm_button = ttk.Button(footer, text="Agregar sin activar", command=self.confirm)
        self.confirm_button.pack(side="right", padx=8)
        self.window.update_idletasks()
        self.window.grab_set()
        self.confirm_button.focus_set()
        self.after = self.window.after(100, self.check_cancel)

    def check_cancel(self):
        self.after = None
        if self.cancelled():
            self.close()
        elif not self.closed:
            self.after = self.window.after(100, self.check_cancel)

    def confirm(self):
        if not self.cancelled():
            self.result = True
        self.close()

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.after is not None:
            self.window.after_cancel(self.after)
            self.after = None
        for label in self.labels:
            label.configure(image="")
        self.labels.clear()
        self.photos.clear()
        self.window.grab_release()
        self.window.destroy()
        if self.previous_grab is not None and self.previous_grab.winfo_exists():
            self.previous_grab.grab_set()


def ask_collection(parent, preview, *, cancelled=lambda: False):
    dialog = CollectionReview(parent, preview, cancelled=cancelled)
    parent.wait_window(dialog.window)
    return dialog.result
