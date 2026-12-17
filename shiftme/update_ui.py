"""Nonblocking update discovery. Worker communicates only immutable results."""
from queue import Queue, Empty
from threading import Thread
from time import monotonic
import tkinter as tk
from tkinter import ttk
import webbrowser
from . import __version__
from .updates import Release, SIGNER_SHA256, CHECK_SECONDS, auto_enabled, set_auto, check_latest, release_asset_url
from .update_install import eligible as eligible_update

AUTO_INTERVAL=6*60*60
MANUAL_INTERVAL=10
UI_CHECK_SECONDS=CHECK_SECONDS+4

def worker(check,queue):
    try:
        queue.put(check())
    except Exception:
        queue.put(Release("error"))

class UpdateUI:
    def __init__(self,window,header,root,*,check=check_latest,clock=monotonic,install=None):
        self.window,self.root,self.check,self.clock=window,root,check,clock
        self.install=install
        self.install_button=None
        self.download_button=None
        self.queue=Queue()
        self.running=False
        self.pending=False
        self.deadline=None
        self.closed=False
        self.last=None
        self.result=None
        self.after=None
        self.dialog=None
        self.status=None
        self.choice=None
        self.check_button=None
        self.notes_button=None
        self.button=ttk.Button(header,text="Actualizaciones",command=self.open)
        self.button.pack(side="right",padx=(0,5))

    def maybe_auto(self):
        if auto_enabled(self.root):
            self.start(automatic=True)

    def start(self,automatic=False):
        if self.closed or self.pending:
            return False
        interval=AUTO_INTERVAL if automatic else MANUAL_INTERVAL
        now=self.clock()
        if self.last is not None and now-self.last<interval:
            return False
        self.last=now
        self.result=None
        self.deadline=now+UI_CHECK_SECONDS
        self.running=self.pending=True
        self.queue=Queue()
        self.render()
        try:
            Thread(target=worker,args=(self.check,self.queue),name="ShiftMeUpdateCheck",daemon=True).start()
        except RuntimeError:
            self.running=self.pending=False
            self.result=Release("error")
            self.render()
            return False
        self.after=self.window.after(150,self.poll)
        return True

    def poll(self):
        self.after=None
        if self.closed:
            return
        if self.running and self.clock()>=self.deadline:
            # Do not let a slow DNS/header read or a late successful response
            # keep the panel spinning or enable an old installer. Keep only
            # one worker in flight until it actually returns.
            self.running=False
            self.result=Release("timeout")
            self.render()
        try:
            result=self.queue.get_nowait()
        except Empty:
            self.after=self.window.after(150,self.poll)
            return
        if self.running:
            self.result=result if isinstance(result,Release) else Release("error")
        self.running=self.pending=False
        self.render()

    def can_install(self):
        if self.closed or self.pending or self.install is None:
            return False
        try:
            eligible_update(self.result,SIGNER_SHA256)
            return True
        except (ValueError,TypeError):
            return False

    def render(self):
        if self.closed:
            return
        self.button.configure(text="Actualizaciones •" if self.result and self.result.state=="available" else "Actualizaciones")
        if self.dialog is None:
            return
        latest=self.result.latest if self.result else None
        if self.running:
            msg="Buscando actualizaciones…"
        elif self.result is None:
            msg="Todavía no se ha consultado el canal estable."
        elif self.result.state=="current":
            msg="Tu versión está al día."
        elif self.result.state=="ahead":
            msg="Tu versión es posterior a la última estable publicada."
        elif self.result.state=="available":
            try:
                release_asset_url(self.result)
                msg="Nueva versión disponible. Consulta las notas oficiales."
            except ValueError:
                msg="Nueva versión anunciada; todavía no hay un instalador oficial verificable."
        elif self.result.state=="timeout":
            msg="La consulta superó el tiempo permitido."
            if self.pending:
                msg+=" Esperando que termine la conexión anterior; puedes cerrar este panel."
        elif self.result.state=="rate_limited":
            msg="El canal oficial limitó las consultas. Intenta más tarde."
        elif self.result.state=="unavailable":
            msg="Canal estable no disponible o sin release publicada."
        else:
            msg="No se pudo comprobar la actualización. Intenta nuevamente."
        msg+="\nVersión actual: "+__version__+"\nÚltima versión: "+(latest or "No disponible")
        if SIGNER_SHA256 is None:
            msg+="\nInstalación automática deshabilitada: falta un firmante aprobado. Las releases sin firma se descargan manualmente desde Notas oficiales; Windows puede mostrar un editor desconocido."
        elif self.result and self.result.state=="available" and not self.running and not self.can_install():
            msg+="\nInstalación deshabilitada: faltan datos válidos del instalador oficial."
        self.status.set(msg)
        self.check_button.configure(state="disabled" if self.pending else "normal")
        self.notes_button.configure(state="normal" if not self.pending and self.result and self.result.page else "disabled")
        eligible=self.can_install()
        self.install_button.configure(state="normal" if eligible else "disabled")
        self.download_button.configure(state="normal" if eligible else "disabled")

    def change_consent(self):
        try:
            set_auto(self.root,bool(self.choice.get()))
            if self.choice.get():
                self.maybe_auto()
        except (OSError,ValueError):
            self.choice.set(auto_enabled(self.root))
            self.status.set("No se pudo guardar el permiso de consulta automática.")

    def open_notes(self):
        if not self.pending and self.result and self.result.page:
            webbrowser.open(self.result.page)

    def open(self):
        if self.closed:
            return
        if self.dialog is not None:
            self.dialog.lift()
            return
        win=tk.Toplevel(self.window)
        self.dialog=win
        win.title("Actualizaciones de ShiftMe")
        win.geometry("490x415")
        win.minsize(450,390)
        win.protocol("WM_DELETE_WINDOW",self.close_dialog)
        panel=ttk.Frame(win,padding=15)
        panel.pack(fill="both",expand=True)
        ttk.Label(panel,text="Canal estable · Windows",font=("Segoe UI",13,"bold")).pack(anchor="w")
        self.status=tk.StringVar(master=win)
        ttk.Label(panel,textvariable=self.status,wraplength=395,justify="left").pack(anchor="w",pady=8)
        self.choice=tk.BooleanVar(master=win,value=auto_enabled(self.root))
        ttk.Checkbutton(panel,text="Consultar automáticamente al iniciar o reanudar",variable=self.choice,command=self.change_consent).pack(anchor="w")
        ttk.Label(panel,text="Consulta pública de GitHub; no se envían imágenes, ajustes ni credenciales.",wraplength=395,justify="left").pack(anchor="w",pady=5)
        actions=ttk.Frame(panel); actions.pack(fill="x",pady=4)
        self.check_button=ttk.Button(actions,text="Buscar ahora",command=self.start)
        self.check_button.pack(side="left")
        self.notes_button=ttk.Button(actions,text="Notas oficiales",command=self.open_notes)
        self.notes_button.pack(side="left",padx=5)
        ttk.Button(actions,text="Cerrar",command=self.close_dialog).pack(side="right")
        self.download_button=ttk.Button(panel,text="Descargar y preparar actualización",command=lambda:self.request_install(download=True))
        self.download_button.pack(anchor="w",pady=3)
        self.install_button=ttk.Button(panel,text="Usar instalador descargado",command=self.request_install)
        self.install_button.pack(anchor="w",pady=3)
        self.render()

    def request_install(self,*,download=False):
        if self.can_install():
            if download:
                self.install(self.result,download=True)
            else:
                self.install(self.result)

    def close_dialog(self):
        win=self.dialog
        self.dialog=None
        if win is not None:
            win.destroy()
        self.status=self.choice=self.check_button=self.notes_button=self.install_button=self.download_button=None

    def close(self):
        self.closed=True
        if self.after is not None:
            try: self.window.after_cancel(self.after)
            except tk.TclError: pass
        self.after=None
        self.close_dialog()
        self.button=None
        self.install=None
        self.window=None
