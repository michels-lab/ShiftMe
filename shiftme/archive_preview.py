"""Cooperative, read-only portable-library preview; Tk stays on its own thread."""
from queue import Queue, Empty
from threading import Event, Lock, Thread
from time import monotonic

class PreviewCancelled(ValueError):
    pass

class PreviewJob:
    """One worker, one terminal result; progress replaces rather than queues."""
    def __init__(self,operation):
        self.operation=operation
        self._cancel=Event()
        self._lock=Lock()
        self._result=Queue(maxsize=1)
        self._progress=("Preparando comprobación",0,1,monotonic())
        self._thread=Thread(target=self._run,name="shiftme-library-preview")
        self._started=False

    def start(self):
        if self._started:
            raise RuntimeError("Preview already started")
        self._started=True
        self._thread.start()

    def cancel(self):
        self._cancel.set()

    @property
    def cancelling(self):
        return self._cancel.is_set()

    def report(self,label,done,total):
        if self.cancelling:
            raise PreviewCancelled("Vista previa cancelada")
        with self._lock:
            self._progress=(label,done,max(1,total),monotonic())

    def snapshot(self):
        with self._lock:
            return self._progress

    def _run(self):
        try:
            self.report("Preparando comprobación",0,1)
            value=self.operation(self.report)
            if self.cancelling:
                raise PreviewCancelled("Vista previa cancelada")
            self._result.put((True,value))
        except Exception as exc:
            self._result.put((False,exc))

    def poll(self):
        try:
            result=self._result.get_nowait()
        except Empty:
            return None
        self._thread.join()
        return result

def wait_preview(parent,job):
    """Run a read-only preview with a modal, cancellable progress surface.

    The worker has no Tk objects or profile write access. A cancellation
    waits for the next bounded archive read/decode checkpoint.
    """
    import tkinter as tk
    from tkinter import ttk
    window=tk.Toplevel(parent)
    window.title("Comprobar biblioteca ShiftMe")
    window.transient(parent)
    window.resizable(False,False)
    frame=ttk.Frame(window,padding=18)
    frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="Validando el respaldo antes de importar",font=("Segoe UI",12,"bold")).pack(anchor="w")
    status=ttk.Label(frame,text="Preparando comprobación",wraplength=400)
    status.pack(anchor="w",pady=(10,6))
    bar=ttk.Progressbar(frame,mode="determinate",length=400,maximum=100)
    bar.pack(fill="x")
    ttk.Label(frame,text="Todavía no se han modificado los datos de ShiftMe.",wraplength=400).pack(anchor="w",pady=8)
    button=ttk.Button(frame,text="Cancelar")
    button.pack(anchor="e")
    result=[]
    def cancel():
        job.cancel()
        button.configure(state="disabled")
        status.configure(text="Cancelando al terminar la lectura actual…")
    button.configure(command=cancel)
    window.protocol("WM_DELETE_WINDOW",cancel)
    window.bind("<Escape>",lambda _:cancel())
    def update():
        terminal=job.poll()
        if terminal is not None:
            result.append(terminal)
            window.grab_release()
            window.destroy()
            return
        label,done,total,changed=job.snapshot()
        if job.cancelling:
            text="Cancelando al terminar la lectura actual…"
            button.configure(state="disabled")
        elif monotonic()-changed>15:
            text=label+" — sin nuevo progreso; comprobando el bloque actual…"
        else:
            text=label
        status.configure(text=text)
        bar.configure(value=max(0,min(100,100*done/total)))
        window.after(100,update)
    if not window.winfo_viewable():
        window.wait_visibility()
    window.grab_set()
    button.focus_set()
    job.start()
    window.after(100,update)
    parent.wait_window(window)
    if not result:
        job.cancel()
        raise PreviewCancelled("Vista previa interrumpida")
    success,value=result[0]
    if job.cancelling:
        raise PreviewCancelled("Vista previa cancelada")
    if not success:
        raise value
    return value
