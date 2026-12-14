"""Native six-frame confirmation; only a confirmed selection is imported."""
import tkinter as tk
from tkinter import ttk
from .core import PHASE_LABELS


def dimension_text(frame):
    w,h = frame.dimensions
    result = f"Original: {w} × {h}"
    if frame.render_dimensions and frame.render_dimensions != frame.dimensions:
        rw,rh = frame.render_dimensions
        result += f"\nFondo: {rw} × {rh}"
    return result


class CollectionReview:
    def __init__(self, parent, preview, *, cancelled=lambda: False, additional=(), sources=()):
        self.result = False
        self.closed = False
        self.cancelled = cancelled
        self.photos = []
        self.previews = (preview, *additional)
        self.sources = tuple(sources)
        if self.sources and len(self.sources) != len(self.previews):
            raise ValueError("Las fuentes no coinciden con los paquetes revisados.")
        self.included = set(range(len(self.previews)))
        self.selected_indices = ()
        self.current_index = 0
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
        if len(self.previews) > 1:
            ttk.Label(body, text=f"{len(self.previews)} paquetes · {sum(p.original_bytes for p in self.previews)/1048576:.1f} MiB").pack(anchor="w")
            self.selector = ttk.Combobox(body, state="readonly",
                values=[f"{i+1}. {p.name}" for i,p in enumerate(self.previews)], width=60)
            self.selector.current(0)
            self.selector.pack(fill="x", pady=(4, 8))
            self.selector.bind("<<ComboboxSelected>>", lambda _: self.show_preview(self.selector.current()))
            controls = ttk.Frame(body)
            controls.pack(fill="x", pady=(0,5))
            self.include_var = tk.BooleanVar(master=self.window,value=True)
            ttk.Checkbutton(controls,text="Incluir este paquete",variable=self.include_var,
                            command=self.toggle_current).pack(side="left")
            ttk.Button(controls,text="Todos",command=lambda:self.include_all(True)).pack(side="right")
            ttk.Button(controls,text="Ninguno",command=lambda:self.include_all(False)).pack(side="right",padx=4)
            self.selection_label = ttk.Label(body)
            self.selection_label.pack(anchor="w")
        self.name_label = ttk.Label(body, text=preview.name, font=("Segoe UI", 17, "bold"), wraplength=620)
        self.name_label.pack(anchor="w")
        self.info_label = ttk.Label(body, text=f"6 imágenes verificadas · {preview.original_bytes / 1048576:.1f} MiB", wraplength=620)
        self.info_label.pack(anchor="w", pady=(2, 4))
        self.source_label = ttk.Label(body, text=self.sources[0] if self.sources else "",wraplength=620)
        if self.sources:
            self.source_label.pack(anchor="w",pady=(0,4))
        grid = ttk.Frame(body)
        grid.pack(fill="both", expand=True)
        self.labels = []
        self.dimension_labels = []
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
            dimension = ttk.Label(tile, text=dimension_text(frame))
            dimension.pack(anchor="w")
            self.dimension_labels.append(dimension)
        ttk.Label(body, text="Solo se agregan los paquetes incluidos. Las dimensiones originales se distinguen del fondo adaptado. No se modifica el fondo activo ni la programación.",
                  wraplength=620).pack(anchor="w", pady=(8, 10))
        footer = ttk.Frame(body)
        footer.pack(fill="x")
        ttk.Button(footer, text="Cancelar", command=self.close).pack(side="right")
        caption = "Agregar sin activar" if len(self.previews)==1 else f"Agregar {len(self.previews)} sin activar"
        self.confirm_button = ttk.Button(footer, text=caption, command=self.confirm)
        self.confirm_button.pack(side="right", padx=8)
        self.refresh_selection()
        self.window.update_idletasks()
        self.window.grab_set()
        self.confirm_button.focus_set()
        self.after = self.window.after(100, self.check_cancel)

    def show_preview(self, index):
        if not 0 <= index < len(self.previews):
            return
        self.current_index = index
        if len(self.previews)>1:
            self.include_var.set(index in self.included)
        if self.sources:
            self.source_label.configure(text=self.sources[index])
        preview = self.previews[index]
        self.name_label.configure(text=preview.name)
        self.info_label.configure(text=f"6 imágenes verificadas · {preview.original_bytes / 1048576:.1f} MiB")
        photos = [tk.PhotoImage(master=self.window, data=f.thumbnail, format="PPM") for f in preview.phases]
        for label, dimension, photo, frame in zip(self.labels, self.dimension_labels, photos, preview.phases):
            label.configure(image=photo)
            dimension.configure(text=dimension_text(frame))
        self.photos = photos

    def toggle_current(self):
        if self.include_var.get():
            self.included.add(self.current_index)
        else:
            self.included.discard(self.current_index)
        self.refresh_selection()

    def include_all(self, enabled):
        self.included = set(range(len(self.previews))) if enabled else set()
        self.include_var.set(self.current_index in self.included)
        self.refresh_selection()

    def refresh_selection(self):
        count = len(self.included)
        if len(self.previews)>1:
            self.selection_label.configure(text=f"Incluidos: {count} de {len(self.previews)}")
            self.confirm_button.configure(text=f"Agregar {count} sin activar",
                                          state="normal" if count else "disabled")
        else:
            self.confirm_button.configure(state="normal" if count else "disabled")

    def check_cancel(self):
        self.after = None
        if self.cancelled():
            self.close()
        elif not self.closed:
            self.after = self.window.after(100, self.check_cancel)

    def confirm(self):
        if self.cancelled():
            self.close()
            return
        if not self.included:
            return
        self.selected_indices = tuple(sorted(self.included))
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
        if hasattr(self,"include_var"):
            self.include_var = None
        self.window.grab_release()
        self.window.destroy()
        if self.previous_grab is not None and self.previous_grab.winfo_exists():
            self.previous_grab.grab_set()


def ask_collection(parent, preview, *, cancelled=lambda: False):
    dialog = CollectionReview(parent, preview, cancelled=cancelled)
    parent.wait_window(dialog.window)
    return dialog.result

def ask_collections(parent, previews, *, cancelled=lambda: False, sources=()):
    """Return the explicit reviewed positions, or an empty tuple on cancellation."""
    if not previews:
        return ()
    dialog = CollectionReview(parent, previews[0], additional=previews[1:],
                              cancelled=cancelled, sources=sources)
    parent.wait_window(dialog.window)
    return dialog.selected_indices
