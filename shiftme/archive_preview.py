"""Tk adapter for the shared archive worker."""
from time import monotonic
from .archive_worker import PreviewJob,PreviewCancelled

def wait_hidden(parent,job,on_progress=None,*,poll_ms=100):
    """Run a tray-initiated operation without mapping a hidden parent.

    Tk's event loop still processes timers and tray messages. No grab or
    visibility wait is possible while the dashboard is withdrawn.
    """
    import tkinter as tk
    done=tk.BooleanVar(master=parent,value=False)
    result=[]
    pending=None
    def update():
        nonlocal pending
        pending=None
        terminal=job.poll()
        if terminal is not None:
            result.append(terminal)
            done.set(True)
            return
        if on_progress is not None:
            on_progress(*job.snapshot())
        pending=parent.after(poll_ms,update)
    job.start()
    try:
        # Fast operations should not have to wait a fixed 100 ms per stage.
        # Tk callbacks, progress and cancellation remain on the GUI thread.
        update()
        if not result:
            parent.wait_variable(done)
    finally:
        if pending is not None:
            try:
                parent.after_cancel(pending)
            except tk.TclError:
                pass
        if not result:
            job.cancel()
            job._thread.join()
            terminal=job.poll()
            if terminal is not None:
                result.append(terminal)
    if not result:
        raise RuntimeError("Archive worker did not return a terminal result")
    success,value=result[0]
    if job.cancelling:
        raise PreviewCancelled("Vista previa cancelada")
    if not success:
        raise value
    return value


def wait_preview(parent,job,*,title="Comprobar biblioteca ShiftMe",
                 heading="Validando el respaldo antes de importar",
                 note="Todavía no se han modificado los datos de ShiftMe.",on_progress=None):
    """Show an operation on the GUI thread until its worker has settled.

    Only read-only jobs are cancellable. Confirmed writers never report
    cancellation after promotion. Restore an existing editor's modal grab.
    """
    import tkinter as tk
    from tkinter import ttk
    if parent.state() in ("withdrawn","iconic"):
        return wait_hidden(parent,job,on_progress)
    previous_grab=parent.grab_current()
    window=tk.Toplevel(parent)
    window.title(title)
    window.transient(parent)
    window.resizable(False,False)
    frame=ttk.Frame(window,padding=18)
    frame.pack(fill="both",expand=True)
    ttk.Label(frame,text=heading,font=("Segoe UI",12,"bold")).pack(anchor="w")
    status=ttk.Label(frame,text="Preparando comprobación",wraplength=400)
    status.pack(anchor="w",pady=(10,6))
    bar=ttk.Progressbar(frame,mode="determinate",length=400,maximum=100)
    bar.pack(fill="x")
    ttk.Label(frame,text=note,wraplength=400).pack(anchor="w",pady=8)
    button=ttk.Button(frame,text="Cancelar" if job.cancellable else "En curso",state="normal" if job.cancellable else "disabled")
    button.pack(anchor="e")
    result=[]
    def cancel():
        if not job.cancellable:
            return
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
    if previous_grab is not None and previous_grab.winfo_exists():
        previous_grab.grab_set()
    if not result:
        job.cancel()
        # Never return while a confirmed writer still owns the profile lock.
        job._thread.join()
        terminal=job.poll()
        if not job.cancellable and terminal is not None:
            success,value=terminal
            if success:
                return value
            raise value
        raise PreviewCancelled("Vista previa interrumpida")
    success,value=result[0]
    if job.cancelling:
        raise PreviewCancelled("Vista previa cancelada")
    if not success:
        raise value
    return value
