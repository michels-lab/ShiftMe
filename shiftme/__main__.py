"""Windows dashboard: gallery, live status, explicit recovery and portability."""
from datetime import datetime
from dataclasses import replace
from queue import Empty
import argparse
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from . import __version__
from .core import (PHASES, Schedule, Settings, Controller, data_root,
                   load_settings, save_settings, theme_path, read_bmp, atomic_bytes, minutes)
from .art import scene, preview_ppm
from .windows import apply_wallpaper,primary_display_size
import os
from .runtime import RuntimeScheduler,TICK_SECONDS
from .display import DisplayAdapter,preview as display_preview
from .library import library_health,library_usage,MAX_THEMES
from .theme_draft import ThemeDraft
from .theme_editor import ThemeEditor,RecoveryPicker
from .derived_repair import inspect_repair,repair_derived
from .recovery import candidates, restore, export_selected, import_selected, inspect_selected, validate_theme
from .snapshots import create_generation,recovery_options,restore_generation
from .locking import exclusive,BusyError
from contextlib import ExitStack
from .activation import activation_receiver,notify_existing
from .startup import installed_startup
from .install_lifecycle import installer_presence,remove_owned_startup
from .tray import NativeTray
from .about import About
from .full_backup import export_library,import_library,inspect_library
from .archive_preview import PreviewJob,PreviewCancelled,wait_preview
import zipfile

LABELS=dict(zip(PHASES,("Amanecer","Día","Atardecer","Noche")))
DISPLAY_LABELS={"system":"Windows","fit":"Ajustar","fill":"Rellenar"}
ERRORS=(OSError,ValueError,RuntimeError,KeyError,TypeError,tk.TclError,zipfile.BadZipFile)

class App:
    def __init__(self,window,root,adapter=apply_wallpaper,start_timer=True,*,tray=None,startup=None,background=False,activation=None):
        self.window,self.root=window,Path(root)
        self.settings=load_settings(self.root)
        self._saved_settings=self.settings
        self.display=DisplayAdapter(self.root,adapter,self.display_size)
        self._display_size=None
        self.controller=Controller(self.apply_display,self.resolve)
        self.scheduler=RuntimeScheduler(self.controller)
        self.timer_enabled=start_timer
        self.tray,self.startup=tray,startup
        self.tray_ready=False
        self.background_requested=background
        self.closing=False
        self._tray_after=None
        self._timer_after=None
        self._activation_after=None
        self._preview_after=None
        self._preview_height=220
        self.activation=activation
        self.about_dialog=None
        self.theme_editor=None
        self._library_preview=None
        self.window.protocol("WM_DELETE_WINDOW",self.quit)
        self.window.title("ShiftMe")
        self.window.geometry("820x760")
        self.window.minsize(650,690)
        self.window.configure(bg="#151b2c")
        style=ttk.Style(window)
        style.theme_use("clam")
        style.configure("TFrame",background="#151b2c")
        style.configure("TLabel",background="#151b2c",foreground="#eef0f7")
        style.configure("TCheckbutton",background="#151b2c",foreground="#eef0f7")
        style.configure("TButton",padding=7)
        panel=ttk.Frame(window,padding=18)
        panel.pack(fill="both",expand=True)
        header=ttk.Frame(panel)
        header.pack(fill="x")
        ttk.Label(header,text="ShiftMe",font=("Segoe UI",24,"bold")).pack(side="left")
        ttk.Button(header,text="Acerca de",command=self.about).pack(side="right")
        self.hide_button=ttk.Button(header,text="Bandeja",command=self.hide,state="disabled")
        self.hide_button.pack(side="right",padx=(0,5))
        ttk.Label(panel,text="Your day. Your atmosphere.").pack(anchor="w")
        self.status=tk.StringVar(value="Preferencias locales. Cambio automático opcional.")
        self.live=tk.StringVar()
        ttk.Label(panel,textvariable=self.live).pack(anchor="w",pady=(5,0))
        gallery=ttk.Frame(panel)
        gallery.pack(fill="x",pady=5)
        ttk.Label(gallery,text="Colección").pack(side="left",padx=(0,8))
        self.theme_var=tk.StringVar()
        self.gallery=ttk.Combobox(gallery,textvariable=self.theme_var,state="readonly",width=35)
        self.gallery.pack(side="left",fill="x",expand=True)
        self.gallery.bind("<<ComboboxSelected>>",lambda _:self.show_preview())
        ttk.Button(gallery,text="Nueva",command=self.import_custom).pack(side="left",padx=4)
        ttk.Button(gallery,text="Duplicar",command=self.duplicate_theme).pack(side="left")
        self.health=tk.StringVar(master=window)
        healthrow=ttk.Frame(panel)
        healthrow.pack(fill="x")
        ttk.Label(healthrow,textvariable=self.health).pack(side="left")
        self.recover_button=ttk.Button(healthrow,text="Recuperar copia",command=self.recover_theme,state="disabled")
        self.recover_button.pack(side="right")
        self.refresh_gallery()
        window.bind("<Control-n>",lambda _:self.import_custom())
        window.bind("<Control-d>",lambda _:self.duplicate_theme())
        self.preview=ttk.Label(panel)
        self.preview.pack(pady=6)
        self.preview_phase=tk.StringVar(value=LABELS[self.settings.schedule.phase(datetime.now())])
        phases=ttk.Frame(panel)
        phases.pack(fill="x")
        for phase,label in LABELS.items():
            ttk.Button(phases,text=label,command=lambda p=phase:self.select_phase(p)).pack(side="left",expand=True,fill="x",padx=2)
        times=ttk.Frame(panel)
        times.pack(fill="x",pady=8)
        self.timevars=[]
        for i,phase in enumerate(PHASES):
            ttk.Label(times,text=LABELS[phase]).grid(row=0,column=i,sticky="w")
            var=tk.StringVar(value=self.settings.schedule.times[i])
            self.timevars.append(var)
            ttk.Entry(times,textvariable=var,width=9).grid(row=1,column=i,sticky="w",padx=(0,12))
        self.enabled=tk.BooleanVar(value=self.settings.automatic)
        options=ttk.Frame(panel)
        options.pack(fill="x")
        ttk.Checkbutton(options,text="Cambio automático",variable=self.enabled).pack(side="left")
        self.display_var=tk.StringVar(value=DISPLAY_LABELS[self.settings.display_mode])
        ttk.Label(options,text="Pantalla:").pack(side="left",padx=(10,3))
        display_choice=ttk.Combobox(options,textvariable=self.display_var,state="readonly",width=10,values=list(DISPLAY_LABELS.values()))
        display_choice.pack(side="left")
        display_choice.bind("<<ComboboxSelected>>",lambda _:self.show_preview())
        self.startup_var=tk.BooleanVar(value=False)
        self.startup_button=ttk.Checkbutton(options,text="Iniciar con Windows",variable=self.startup_var,command=self.toggle_startup,state="disabled")
        self.startup_button.pack(side="right")
        self.refresh_startup()
        buttons=ttk.Frame(panel)
        buttons.pack(fill="x",pady=7)
        for title,cmd in (("Guardar",self.save),("Aplicar fase actual",self.apply),("Pausar",self.pause),("Tema original",self.reset_theme)):
            ttk.Button(buttons,text=title,command=cmd).pack(side="left",padx=(0,5))
        backup=ttk.Frame(panel)
        backup.pack(fill="x",pady=(0,6))
        ttk.Button(backup,text="Exportar tema y ajustes",command=self.export).pack(side="left",padx=(0,5))
        ttk.Button(backup,text="Importar respaldo",command=self.import_backup).pack(side="left")
        library=ttk.Frame(panel)
        library.pack(fill="x",pady=(0,5))
        ttk.Button(library,text="Exportar biblioteca completa",command=self.export_all).pack(side="left",padx=(0,5))
        ttk.Button(library,text="Importar biblioteca",command=self.import_all).pack(side="left")
        self.backup_status=tk.StringVar(value="Respaldo automático: pendiente")
        self.backup_label=ttk.Label(panel,textvariable=self.backup_status,wraplength=590)
        self.backup_label.pack(anchor="w")
        self.status_label=ttk.Label(panel,textvariable=self.status,wraplength=590)
        self.status_label.pack(anchor="w")
        window.bind("<Configure>",self.resize_preview,add="+")
        self.show_preview()
        self.update_live()
        if (self.root/"settings.json").exists() or (self.root/"themes").exists():
            self.backup_after_change()
        else:
            self.backup_status.set("Respaldo automático: aún no hay datos personalizados.")
        if self.tray is not None:
            try:
                self.tray.start()
                self._tray_after=self.window.after(100,self.poll_tray)
            except ERRORS as exc:
                self.status.set("Bandeja no disponible: "+str(exc))
        if activation is not None:
            self._activation_after=self.window.after(200,self.poll_activation)
        if start_timer:
            self.tick()

    def backup_after_change(self):
        self.backup_status.set("Verificando respaldo automático de biblioteca…")
        self.window.update_idletasks()
        try:
            count,damaged=create_generation(self.root)
            self.backup_status.set(f"Respaldo automático: {count}/2 generaciones verificadas; {damaged} dañadas conservadas.")
        except ERRORS as exc:
            # A committed preference/import must not be described as failed or rolled back.
            self.backup_status.set("Datos guardados; respaldo pendiente: "+str(exc))

    def refresh_gallery(self,selected=None):
        themes,damaged=library_health(self.root)
        self.damaged=tuple(damaged)
        try:
            count,total=library_usage(self.root)
            usage=f"{count}/{MAX_THEMES} colecciones · {total/1048576:.1f} MiB"
        except (ValueError,OSError):
            usage="Capacidad no verificable"
        self.health.set(usage+(f" · {len(damaged)} dañadas" if damaged else ""))
        self.recover_button.configure(state="normal" if damaged else "disabled")
        self.choices={f"{t.name} [{t.id[:8]}]":t.id for t in themes}
        target=selected or self.settings.theme
        if target not in self.choices.values():
            self.choices["Tema no disponible ["+target[:8]+"]"]=target
        self.gallery.configure(values=list(self.choices))
        self.theme_var.set(next(k for k,v in self.choices.items() if v==target))

    def selected_theme(self):
        return self.choices[self.theme_var.get()]

    def resolve(self,theme,phase):
        if theme=="horizon":
            path=self.root/"generated"/(phase+".bmp")
            try:
                read_bmp(path)
            except (OSError,ValueError):
                atomic_bytes(path,scene(phase))
            return path
        return theme_path(self.root,theme,phase)

    def display_size(self):
        if os.name=="nt":
            return primary_display_size()
        return self.window.winfo_screenwidth(),self.window.winfo_screenheight()

    def selected_display(self):
        return next(k for k,v in DISPLAY_LABELS.items() if v==self.display_var.get())

    def apply_display(self,path):
        self.display.apply(path,self.settings.display_mode)

    def reconcile_display(self):
        if self.settings.automatic:
            self.scheduler.reset()
        self._display_size=None

    def select_phase(self,phase):
        self.preview_phase.set(LABELS[phase])
        self.show_preview()

    def resize_preview(self,event):
        if self.closing or event.widget is not self.window:
            return
        desired=max(150,min(285,event.height-500))
        if desired==self._preview_height:
            return
        self._preview_height=desired
        if self._preview_after is not None:
            self.window.after_cancel(self._preview_after)
        self._preview_after=self.window.after(120,self._resize_done)

    def _resize_done(self):
        self._preview_after=None
        if not self.closing:
            self.show_preview()

    def show_preview(self):
        try:
            phase=next(k for k,v in LABELS.items() if v==self.preview_phase.get())
            data=read_bmp(self.resolve(self.selected_theme(),phase))
            data=display_preview(data,self.display_size(),self.selected_display())
            self.photo=tk.PhotoImage(data=preview_ppm(data,560,self._preview_height),format="PPM")
            self.preview.configure(image=self.photo,text="")
        except ERRORS as exc:
            self.preview.configure(image="",text="Sin vista previa")
            self.status.set("Vista previa no disponible: "+str(exc))

    def proposed(self,theme=None):
        return Settings(Schedule(tuple(v.get() for v in self.timevars)),theme or self.selected_theme(),self.enabled.get(),self.selected_display())

    def commit(self,new):
        if new.theme!="horizon":
            for p in PHASES:
                self.resolve(new.theme,p)
        changed=new!=self._saved_settings or not (self.root/"settings.json").exists()
        if changed:
            save_settings(self.root,new,expected=self._saved_settings)
            self._saved_settings=new
        mode_changed=new.display_mode!=self.settings.display_mode
        self.settings=new
        if mode_changed:
            self.scheduler.reset()
        if changed:
            self.backup_after_change()
        if not new.automatic:
            self.scheduler.reset()
        self.update_live()

    def save(self):
        try:
            self.commit(self.proposed())
            self.status.set("Preferencias guardadas.")
            return True
        except ERRORS as exc:
            messagebox.showerror("ShiftMe",str(exc))
            return False

    def apply(self):
        if self.save():
            try:
                self.scheduler.apply_now(self.settings)
                self.status.set("Fondo actual aplicado.")
            except ERRORS as exc:
                self.status.set("No se pudo aplicar: "+str(exc))

    def pause(self):
        # Invalid unsaved edits must not prevent an immediate safety pause.
        old=self.settings
        paused=replace(old,automatic=False)
        self.settings=paused
        self.enabled.set(False)
        self.scheduler.reset()
        self.update_live()
        try:
            save_settings(self.root,paused,expected=self._saved_settings)
            self._saved_settings=paused
            self.backup_after_change()
            self.status.set("Automatización pausada.")
        except ERRORS as exc:
            self.status.set("Pausado en esta sesión; no se guardó: "+str(exc))

    def resume(self):
        try:
            self.commit(replace(self.settings,automatic=True))
            self.enabled.set(True)
            self.status.set("Automatización reactivada.")
        except ERRORS as exc:
            self.status.set("No se reactivó: "+str(exc))

    def refresh_startup(self):
        if self.startup is None: return
        try:
            state=self.startup.state()
            self.startup_var.set(state=="on")
            self.startup_button.configure(state="disabled" if state=="conflict" else "normal")
            if state=="conflict":
                self.status.set("Otra entrada de inicio de ShiftMe está presente; se conservó.")
        except ERRORS as exc:
            self.startup_button.configure(state="disabled")
            self.status.set("Inicio no disponible: "+str(exc))

    def toggle_startup(self):
        if self.startup is None: return
        try:
            self.startup.set_enabled(bool(self.startup_var.get()))
            self.status.set("Preferencia de inicio con Windows verificada.")
        except ERRORS as exc:
            self.status.set("No se modificó el inicio: "+str(exc))
        finally:
            self.refresh_startup()

    def hide(self):
        if getattr(self,"_library_preview",None) is not None:
            self.show()
            return
        if self.tray_ready:
            self.window.withdraw()
        else:
            self.show()
            self.status.set("Bandeja no disponible; ShiftMe sigue visible.")

    def show(self):
        self.window.deiconify()
        self.window.lift()

    def poll_tray(self):
        if self.closing: return
        if self._tray_after is not None:
            try: self.window.after_cancel(self._tray_after)
            except tk.TclError: pass
            self._tray_after=None
        try:
            while True:
                event,detail=self.tray.events.get_nowait()
                if event=="ready":
                    self.tray_ready=True
                    self.hide_button.configure(state="normal")
                    if self.background_requested:
                        self.background_requested=False
                        self.hide()
                elif event in ("error","stopped"):
                    self.tray_ready=False
                    self.background_requested=False
                    self.hide_button.configure(state="disabled")
                    self.show()
                    self.status.set("Bandeja no disponible: "+(detail or "se detuvo"))
                elif event in ("system-resume","display-change"):
                    self.reconcile_display()
                    if event=="display-change": self.show_preview()
                elif event=="open": self.show()
                elif event=="pause": self.pause()
                elif event=="resume": self.resume()
                elif event=="quit":
                    self.quit()
                    if self.closing:
                        return
        except Empty:
            pass
        if not self.closing:
            self._tray_after=self.window.after(100,self.poll_tray)

    def poll_activation(self):
        if self.closing:
            return
        self._activation_after=None
        try:
            if self.activation():
                self.background_requested=False
                self.show()
        except OSError as exc:
            self.status.set("No se pudo recibir la activación: "+str(exc))
        finally:
            if not self.closing:
                self._activation_after=self.window.after(200,self.poll_activation)

    def quit(self):
        if self.closing:
            return
        job=getattr(self,"_library_preview",None)
        if job is not None:
            job.cancel()
            self.status.set("Cancelando vista previa; vuelve a pulsar Salir cuando termine.")
            return
        self.closing=True
        for pending in (self._tray_after,self._timer_after,self._activation_after,self._preview_after):
            if pending is not None:
                try: self.window.after_cancel(pending)
                except tk.TclError: pass
        self._tray_after=self._timer_after=self._activation_after=self._preview_after=None
        if self.tray is not None:
            self.tray.stop()
        if self.about_dialog is not None:
            self.about_dialog.close()
        if self.theme_editor is not None:
            self.theme_editor.close()
        # Release Tcl variables/images on the GUI thread, before destroying Tk.
        self.preview.configure(image="")
        self.photo=None
        self.timevars.clear()
        for name in ("status","live","theme_var","preview_phase","enabled","startup_var","backup_status","display_var","health"):
            setattr(self,name,None)
        self.window.destroy()

    def _editor_closed(self,editor):
        if self.theme_editor is editor:
            self.theme_editor=None

    def _editor_saved(self,draft):
        ident=draft.commit(self.root)
        try:
            self.backup_after_change()
            self.refresh_gallery(ident)
            self.show_preview()
            self.status.set("Colección guardada. Pulsa Guardar para activarla.")
        except ERRORS as exc:
            self.status.set("Colección guardada; vuelve a abrir la galería: "+str(exc))

    def _open_editor(self,draft_factory):
        if self.theme_editor is not None and not self.theme_editor.closed:
            self.theme_editor.window.lift()
            return
        try:
            self.theme_editor=ThemeEditor(self.window,draft_factory(),self._editor_saved,self._editor_closed)
        except ERRORS as exc:
            messagebox.showerror("ShiftMe",str(exc),parent=self.window)

    def import_custom(self):
        self._open_editor(ThemeDraft)

    def duplicate_theme(self):
        self._open_editor(lambda:ThemeDraft.duplicate(self.root,self.selected_theme()))

    def recover_theme(self):
        if self.theme_editor is not None:
            self.theme_editor.window.lift()
            return
        if not self.damaged:
            return
        choice=RecoveryPicker(self.window,self.damaged).result
        if not choice:
            return
        try:
            plan=inspect_repair(self.root,choice)
        except ERRORS:
            self._open_editor(lambda:ThemeDraft.recover(self.root,choice))
            return
        if not plan.damaged:
            self.refresh_gallery()
            return
        action=messagebox.askyesnocancel("Recuperar colección",f"Se pueden reparar {len(plan.damaged)} BMP sin cambiar los originales ni el ID. Se conservarán los bytes dañados. Si es la colección activa, se pausará la automatización.\n\nSí: reparar. No: crear una copia nueva. Cancelar: no cambiar nada.",parent=self.window)
        if action is None:
            return
        if not action:
            self._open_editor(lambda:ThemeDraft.recover(self.root,choice))
            return
        try:
            count,state=repair_derived(self.root,plan,self._saved_settings)
            self._saved_settings=state
            if self.settings.theme==choice:
                self.settings=replace(self.settings,automatic=False)
                self.enabled.set(False)
                self.scheduler.reset()
            self.refresh_gallery(choice)
            self.show_preview()
            self.update_live()
            self.backup_after_change()
            self.status.set(f"{count} BMP reparados. Originales y colección conservados.")
        except ERRORS as exc:
            self._pause_uncertain_import()
            messagebox.showerror("ShiftMe",str(exc),parent=self.window)

    def reset_theme(self):
        self.refresh_gallery("horizon")
        self.show_preview()

    def export(self):
        dest=filedialog.asksaveasfilename(defaultextension=".shiftme",filetypes=[("ShiftMe","*.shiftme")])
        if dest:
            try:
                export_selected(self.root,self.settings,dest)
                self.status.set("Respaldo de tema activo y horarios verificado.")
            except ERRORS as exc:
                messagebox.showerror("ShiftMe",str(exc))

    def _pause_uncertain_import(self):
        # A confirmed restore may have reached disk before a later error.
        self.settings=replace(self.settings,automatic=False)
        self.enabled.set(False)
        self.scheduler.reset()
        self.update_live()
        self.status.set("Importación no confirmada. Automatización pausada en esta sesión; revisa los datos o reabre ShiftMe.")

    def import_backup(self):
        path=filedialog.askopenfilename(filetypes=[("ShiftMe","*.shiftme")])
        if not path:
            return
        attempted=False
        try:
            settings,name,digest=inspect_selected(path)
            summary=f"Colección: {name}\nHorarios: {', '.join(settings.schedule.times)}\nPantalla: {DISPLAY_LABELS[settings.display_mode]}\n\nImportar sin reemplazar originales y con automatización desactivada?"
            if not messagebox.askyesno("ShiftMe",summary,parent=self.window):
                return
            attempted=True
            self.settings=import_selected(self.root,path,self._saved_settings,expected_digest=digest)
            self._saved_settings=self.settings
            self.backup_after_change()
            self.scheduler.reset()
            for var,value in zip(self.timevars,self.settings.schedule.times):
                var.set(value)
            self.enabled.set(False)
            self.display_var.set(DISPLAY_LABELS[self.settings.display_mode])
            self.refresh_gallery()
            self.show_preview()
            self.update_live()
            self.status.set("Respaldo importado. Automatización desactivada.")
        except ERRORS as exc:
            if attempted:
                self._pause_uncertain_import()
            messagebox.showerror("ShiftMe",str(exc),parent=self.window)

    def export_all(self):
        dest=filedialog.asksaveasfilename(defaultextension=".shiftmelibrary",filetypes=[("Biblioteca ShiftMe","*.shiftmelibrary")])
        if dest:
            try:
                export_library(self.root,self.settings,dest)
                self.status.set("Biblioteca completa exportada y verificada.")
            except ERRORS as exc:
                messagebox.showerror("ShiftMe",str(exc))

    def import_all(self):
        if getattr(self,"_library_preview",None) is not None:
            return
        path=filedialog.askopenfilename(filetypes=[("Biblioteca ShiftMe","*.shiftmelibrary")])
        if not path:
            return
        attempted=False
        try:
            job=PreviewJob(lambda progress:inspect_library(path,with_receipt=True,progress=progress))
            self._library_preview=job
            try:
                settings,names,receipt=wait_preview(self.window,job)
            finally:
                self._library_preview=None
            summary=f"Agregar {len(names)} colecciones sin reemplazar las actuales.\nHorarios: {', '.join(settings.schedule.times)}\nPantalla: {DISPLAY_LABELS[settings.display_mode]}\n\nLa automatización quedará desactivada. ¿Continuar?"
            if not messagebox.askyesno("ShiftMe",summary,parent=self.window):
                return
            attempted=True
            self.settings,count=import_library(self.root,path,self._saved_settings,expected_digest=receipt)
            self._saved_settings=self.settings
            self.backup_after_change()
            self.scheduler.reset()
            for var,value in zip(self.timevars,self.settings.schedule.times):
                var.set(value)
            self.enabled.set(False)
            self.display_var.set(DISPLAY_LABELS[self.settings.display_mode])
            self.refresh_gallery()
            self.show_preview()
            self.update_live()
            self.status.set(f"{count} colecciones agregadas. Automatización desactivada.")
        except PreviewCancelled:
            self.status.set("Vista previa cancelada. No se importaron colecciones.")
        except ERRORS as exc:
            if attempted:
                self._pause_uncertain_import()
            messagebox.showerror("ShiftMe",str(exc),parent=self.window)

    def update_live(self,now=None):
        now=now or datetime.now()
        current=self.settings.schedule.phase(now)
        point=now.hour*60+now.minute
        next_phase=next(((phase,start) for phase,start in zip(PHASES,self.settings.schedule.times) if minutes(start)>point),("dawn",self.settings.schedule.times[0]))
        self.live.set("Ahora: "+LABELS[current]+"  ·  Próximo: "+LABELS[next_phase[0]]+" "+next_phase[1]+"  ·  "+("Automático" if self.settings.automatic else "Pausado"))

    def tick(self):
        if self.closing:
            return
        try:
            now=datetime.now()
            if self.settings.display_mode!="system":
                size=self.display_size()
                if self._display_size is not None and size!=self._display_size:
                    self.reconcile_display()
                    self.show_preview()
                self._display_size=size
            self.update_live(now)
            result=self.scheduler.tick(self.settings,now)
            if result.state in ("applied","reconciled"):
                prefix="Fondo reconciliado: " if result.state=="reconciled" else "Fondo actualizado: "
                self.status.set(prefix+LABELS[self.settings.schedule.phase(now)])
            elif result.state=="retry":
                self.status.set(f"Cambio pendiente; reintento en {result.retry_seconds} s: {result.error}")
        except ERRORS as exc:
            self.status.set("Cambio pendiente: "+str(exc))
        finally:
            if not self.closing:
                self._timer_after=self.window.after(TICK_SECONDS*1000,self.tick)

    def _about_closed(self,dialog):
        if self.about_dialog is dialog:
            self.about_dialog=None

    def about(self):
        try:
            existing=getattr(self,"about_dialog",None)
            if existing is not None and not existing.closed and existing.window.winfo_exists():
                existing.window.lift()
                return
            dialog=About(self.window,on_close=self._about_closed)
            try:
                dialog.validate_layout()
            except ERRORS:
                dialog.close()
                raise
            self.about_dialog=dialog
        except ERRORS as exc:
            messagebox.showerror("Acerca de — no disponible",str(exc))

def recover_ui(window,root):
    # Prefer preserving current settings and ID when only a derived image failed.
    try:
        current=load_settings(root)
        plan=inspect_repair(root,current.theme) if current.theme!="horizon" else None
    except ERRORS:
        plan=None
    if plan is not None and plan.damaged:
        if messagebox.askyesno("Reparación de ShiftMe",f"Reparar {len(plan.damaged)} imágenes derivadas, conservar originales y horarios actuales, y pausar la automatización?",parent=window):
            repair_derived(root,plan,current)
            return True
    options=candidates(root)
    for slot,settings,state in options:
        if messagebox.askyesno("Recuperación de ShiftMe",f"Respaldo {slot}\nHorarios: {', '.join(settings.schedule.times)}\nTema: {settings.theme}\nRestaurar con automatización desactivada?"):
            restore(root,slot,state)
            return True
    for item,state in recovery_options(root):
        if messagebox.askyesno("Recuperación de biblioteca",f"Generación: {item.path.name}\n{item.count} colecciones. Restaurar sin reemplazar las actuales y con cambios automáticos desactivados? Si falta capacidad, solo se reutilizarán colecciones idénticas verificadas."):
            restore_generation(root,item,state)
            return True
    return False

def main(argv=None):
    cli=argparse.ArgumentParser(prog="ShiftMe")
    modes=cli.add_mutually_exclusive_group()
    modes.add_argument("--background",action="store_true")
    modes.add_argument("--remove-owned-startup",action="store_true",help=argparse.SUPPRESS)
    args=cli.parse_args(argv)
    if args.remove_owned_startup:
        try:
            remove_owned_startup(data_root(),installed_startup())
            return 0
        except ERRORS:
            return 1
    window=None
    try:
        root=data_root()
        with ExitStack() as stack:
            stack.enter_context(installer_presence())
            try:
                stack.enter_context(exclusive(root/"app.lock"))
            except BusyError:
                if notify_existing(root,show=not args.background):
                    return 0
                raise RuntimeError("La instancia activa no está lista; vuelve a abrir ShiftMe.")
            activation=stack.enter_context(activation_receiver(root))
            window=tk.Tk()
            try:
                validate_theme(root,load_settings(root))
            except ERRORS:
                if not recover_ui(window,root):
                    raise ValueError("Recuperación cancelada o no disponible. Originales conservados.")
            startup=None
            try:
                startup=installed_startup()
            except ERRORS:
                pass
            App(window,root,tray=NativeTray(),startup=startup,background=args.background,activation=activation)
            window.mainloop()
    except ERRORS as exc:
        try:
            if window is None:
                window=tk.Tk()
                window.withdraw()
            messagebox.showerror("ShiftMe — inicio","No se iniciaron cambios automáticos.\n"+str(exc),parent=window)
            window.destroy()
        except tk.TclError:
            pass
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
