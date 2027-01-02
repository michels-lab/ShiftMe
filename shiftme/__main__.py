"""Windows dashboard: gallery, live status, explicit recovery and portability."""
from datetime import datetime
from dataclasses import replace
from queue import Empty
import argparse
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from . import __version__
from .core import (PHASES, PHASE_LABELS, Schedule, Settings, data_root,
                   load_settings, save_settings, minutes)
from .windows import apply_wallpaper,primary_display_size,get_wallpaper
from .desktop_guard import CONFLICTS
import os
import json
from .runtime import RuntimeScheduler,TickPlan,TICK_SECONDS
from .native_events import NativeEventBatch,EVENTS as NATIVE_EVENTS,BATCH_MS
from .wallpaper_engine import (JobSlot,MutationGate,PreviewRequest,ApplyRequest,render_preview,apply_request,preview_cache_side)
from .thumbnail_cache import warm_phase
from .runtime_diagnostics import Journal,export_report
from .display import DisplayAdapter
from .monitor_wallpaper import MonitorAdapter,ALL_MODES,native_desktop
from .library import gallery_snapshot,MAX_THEMES
from .theme_draft import ThemeDraft
from .theme_editor import ThemeEditor,RecoveryPicker
from .derived_repair import inspect_repair,repair_derived
from .recovery import candidates, restore, export_selected, import_selected, inspect_selected, validate_theme, receipt, bounded_settings_bytes
from .snapshots import create_generation,recovery_options,restore_generation,inventory
from .locking import exclusive,BusyError
from contextlib import ExitStack,contextmanager
from .activation import activation_receiver,notify_existing
from .startup import installed_startup
from .install_lifecycle import installer_presence,remove_owned_startup,SetupBusyError
from .tray import NativeTray
from .about import About
from .update_ui import UpdateUI
from .update_install import prepare as prepare_update, handoff as handoff_update, discard as discard_update
from .product_brand import tk_product_icon
from .full_backup import export_library,import_library,inspect_library,_all_ids
from .backup_verify import verify_backup,summary as backup_verification_summary
from .backup_coordinator import BackupCoordinator,ProgressPresentation
from .archive_preview import PreviewJob,PreviewCancelled,wait_preview
from .archive_publish import notify
from .collection_import import PartialCollectionImport
from .collection_transport import inspect_selection,add_selection
from .collection_review import ask_collections
from .personal_worlds import included_root, receipt as included_receipt, inspect_included_one, gallery_choices
from .visual_theme import configure as configure_theme
from .world_browser import WorldBrowser
from .window_geometry import initial_geometry
from .preview_lifecycle import PreviewLifecycle,PreviewKey
from .preview_surface import PreviewSurface
from .home_geometry import home_geometry
from .home_surface import HomeSurface
from .dpi import enable_dpi_awareness,invalidate_window_tree,cloak_dashboard,flush_compositor
from .splash import StartupSplash
from .recovery import export_collection
from .collection_export import export_collection_lot
from .collection_share import ask_share, shareable_themes
import zipfile

LABELS=PHASE_LABELS
DISPLAY_LABELS={"system":"Windows","fit":"Ajustar","fill":"Rellenar","fit_all":"Ajustar todas","fill_all":"Rellenar todas"}
ERRORS=(OSError,ValueError,RuntimeError,KeyError,TypeError,tk.TclError,zipfile.BadZipFile)

class App:
    def __init__(self,window,root,adapter=apply_wallpaper,start_timer=True,*,tray=None,startup=None,background=False,activation=None,initial_backup=None,verified_settings=None,monitor_backend=None,initial_gallery=None,startup_preparing=False):
        self.window,self.root=window,Path(root)
        self._startup_preparing=startup_preparing
        self._startup_cloaked=False
        self._painting=False
        self._runtime_started=False
        self._startup_backup_deferred=False
        self.settings=load_settings(self.root)
        if verified_settings is not None and self.settings!=verified_settings:
            raise ValueError("Los ajustes cambiaron durante el arranque; vuelve a abrir ShiftMe.")
        self._saved_settings=self.settings
        self.journal=Journal()
        self.journal.record("session-start",self.settings,background=background)
        # The historical file stays untouched until the user explicitly saves.
        primary=self.root/"settings.json"
        self._schedule_migration=False
        if primary.is_file():
            self._schedule_migration=json.loads(bounded_settings_bytes(primary).decode("utf-8")).get("schema") in (1,2)
        # Production geometry providers are detached from Tk. Capture the
        # non-Windows fixture fallback once on the GUI thread.
        fallback=(window.winfo_screenwidth(),window.winfo_screenheight())
        self.display=DisplayAdapter(self.root,adapter,primary_display_size if os.name=="nt" else lambda:fallback,
            readback=get_wallpaper if os.name=="nt" and adapter is apply_wallpaper else None)
        backend=monitor_backend or (native_desktop if os.name=="nt" and adapter is apply_wallpaper else None)
        self.monitor_display=MonitorAdapter(self.root,backend) if backend is not None else None
        self._display_size=None
        self.scheduler=RuntimeScheduler()
        self._apply_job=JobSlot()
        self._preview_job=JobSlot()
        self._warm_after=None
        self._warm_key=None
        self._warm_remaining=[]
        self._warm_context=None
        self._geometry_job=JobSlot()
        self._geometry_context=None
        self._apply_context=None
        self._preview_pending=None
        self._preview_lifecycle=PreviewLifecycle()
        self._preview_generation=0
        self._preview_visibility_after=None
        self._repaint_after=None
        self._home_layout_after=None
        self._layout_initialized=False
        self._window_size=None
        self._wrap_width=None
        self._preview_active_generation=0
        self._worker_after=None
        self._wallpaper_epoch=0
        self._manual_pending=False
        self.timer_enabled=start_timer
        self.tray,self.startup=tray,startup
        self.tray_ready=False
        self.background_requested=background
        self.closing=False
        self._tray_after=None
        self._native_after=None
        self._native_batch=NativeEventBatch()
        self._timer_after=None
        self._activation_after=None
        self._preview_after=None
        self._preview_height=120
        self._preview_width=300
        self._wide=False
        self.activation=activation
        self.about_dialog=None
        self.world_browser=None
        self.theme_editor=None
        self._archive_active=False
        self._archive_job=None
        self._archive_quit=False
        self._exit_pending=False
        self._archive_pause=False
        self._pause_serial=0
        self._archive_ready=False
        backup_root=self.root
        self._backup_lane=BackupCoordinator(lambda progress:create_generation(backup_root,progress=progress))
        self._backup_progress=ProgressPresentation()
        self.window.protocol("WM_DELETE_WINDOW",self.quit)
        self.window.title("ShiftMe")
        initial_geometry(self.window,(1000,810),(650,650))
        configure_theme(window)
        panel=ttk.Frame(window,padding=(14,10))
        panel.pack(fill="both",expand=True)
        header=ttk.Frame(panel)
        panel.columnconfigure(0,weight=1)
        panel.rowconfigure(3,weight=1)
        header.grid(row=0,column=0,sticky="ew")
        self._product_icon=tk_product_icon(window,44)
        self.window.iconphoto(True,self._product_icon)
        self.product_header=ttk.Label(header,text="ShiftMe",image=self._product_icon,compound="left",font=("Segoe UI",24,"bold"))
        self.product_header.pack(side="left")
        self.about_button=ttk.Button(header,text="Acerca de",command=self.about)
        self.about_button.pack(side="right")
        self.hide_button=ttk.Button(header,text="Bandeja",command=self.hide,state="disabled")
        self.hide_button.pack(side="right",padx=(0,5))
        self.prepared_update=None
        self.updates=UpdateUI(window,header,self.root,install=self.install_update)
        self.status=tk.StringVar(value=("Horario anterior migrado a seis fases; automatización pausada. Revisa y guarda los horarios." if self._schedule_migration else "Elige un ambiente y guarda los cambios cuando esté listo."))
        self.live=tk.StringVar()
        # One navigation model, with shared status and persistent identity.
        self.navigation=ttk.Frame(panel)
        self.navigation.grid(row=1,column=0,sticky="ew",pady=(10,6))
        self.page_buttons={}
        for key,title in (("home","Ambiente"),("schedule","Programación"),("library","Biblioteca")):
            button=ttk.Button(self.navigation,text=title,style="Nav.TButton",
                              command=lambda page=key:self.show_page(page))
            button.pack(side="left",padx=(0,6))
            self.page_buttons[key]=button
        self.live_label=ttk.Label(panel,textvariable=self.live,style="Muted.TLabel")
        self.live_label.grid(row=2,column=0,sticky="ew",pady=(0,9))
        self.pages=ttk.Frame(panel)
        self.pages.grid(row=3,column=0,sticky="nsew")
        self.pages.columnconfigure(0,weight=1)
        self.pages.rowconfigure(0,weight=1)
        self.home_page=ttk.Frame(self.pages)
        self.home_page.columnconfigure(0,weight=1)
        self.home_page.rowconfigure(1,weight=1)
        self.library_page=ttk.Frame(self.pages)
        self.library_page.columnconfigure(0,weight=1)
        self.library_page.columnconfigure(1,weight=1)
        gallery_card=ttk.Frame(self.home_page,style="Card.TFrame",padding=(14,10))
        gallery_card.grid(row=0,column=0,sticky="ew",pady=(0,10))
        # A single layout owner: the input and right action are siblings,
        # not grandchildren whose native resize may lag the card geometry.
        gallery_card.columnconfigure(1,weight=1)
        ttk.Label(gallery_card,text="Tu ambiente",style="CardTitle.TLabel").grid(row=0,column=0,sticky="w",padx=(0,12))
        self.theme_var=tk.StringVar()
        self.gallery=ttk.Combobox(gallery_card,textvariable=self.theme_var,state="readonly",width=20)
        self.gallery.grid(row=0,column=1,sticky="ew")
        self.gallery.bind("<<ComboboxSelected>>",self.choose_gallery_theme)
        self.worlds_button=ttk.Button(gallery_card,text="Explorar mundos",command=self.open_worlds,style="Accent.TButton")
        self.worlds_button.grid(row=0,column=2,sticky="e",padx=(10,0))
        self.health=tk.StringVar(master=window)
        ttk.Label(gallery_card,textvariable=self.health,style="CardMuted.TLabel").grid(row=1,column=0,columnspan=3,sticky="w",pady=(6,0))
        self.build_library_page()
        self.refresh_gallery(snapshot=initial_gallery)
        window.bind("<Control-n>",lambda _:self.import_custom())
        window.bind("<Control-d>",lambda _:self.duplicate_theme())
        window.bind("<Control-u>",lambda _:self.updates.open())
        window.bind("<Control-g>",lambda _:self.focus_gallery())
        # Handle the physical number-row keys consistently across Windows layouts.
        # With Ctrl held, Tk may report punctuation keysyms instead of the digit.
        window.bind_all("<Control-KeyPress>",self.navigate_shortcut,add="+")
        window.bind("<Control-b>",lambda _:self.open_worlds())
        self.workspace=ttk.Frame(self.home_page)
        self.workspace.grid(row=1,column=0,sticky="nsew")
        self.workspace.columnconfigure(0,weight=1)
        self.workspace.rowconfigure(0,weight=1)
        self.hero=HomeSurface(self.workspace)
        self.hero.grid(row=0,column=0,sticky="nsew",pady=(0,8))
        # Explicit allocation from the card's current client size. Tk's
        # nested grid sizing could retain a prior maximized width on restore;
        # the image and controls no longer negotiate the card's geometry.
        self.follow_current=True
        self.preview_phase=tk.StringVar(value=LABELS[self.settings.schedule.phase(datetime.now())])
        self._phase_layout_trace=self.preview_phase.trace_add("write",lambda *_:self._schedule_home_layout())
        self.hero_title=ttk.Label(self.hero,text="Vista del escritorio",style="CardTitle.TLabel")
        self.preview_heading=ttk.Label(self.hero,textvariable=self.preview_phase,style="PhaseTitle.TLabel")
        self.preview=PreviewSurface(self.hero)
        self.phase_buttons={}
        for phase,label in LABELS.items():
            self.phase_buttons[phase]=ttk.Button(self.hero,text=label,command=lambda p=phase:self.select_phase(p),style="Phase.TButton")
        self.follow_button=ttk.Button(self.hero,text="Ahora",command=self.follow_phase,style="Phase.TButton")
        self.hero_footer=ttk.Label(self.hero,text="Vista independiente del horario.",style="CardMuted.TLabel")
        self.apply_preview_button=ttk.Button(self.hero,text="Aplicar vista",command=self.apply_preview_phase,style="Accent.TButton")
        self.save_theme_button=ttk.Button(self.hero,text="Guardar cambios",command=self.save)
        self.hero.bind("<Configure>",self._schedule_home_layout,add="+")
        self.hero.bind("<Map>",self._schedule_home_layout,add="+")
        self.controls=ttk.Frame(self.workspace,style="Card.TFrame",padding=(14,10))
        self.controls.grid(row=0,column=0,sticky="nsew",pady=(0,8))
        schedule_heading=ttk.Frame(self.controls,style="Surface.TFrame")
        schedule_heading.pack(fill="x",pady=(0,3))
        ttk.Label(schedule_heading,text="Ritmo del día",style="CardTitle.TLabel").pack(side="left")
        self.edit_state=tk.StringVar(value="")
        self.edit_label=ttk.Label(schedule_heading,textvariable=self.edit_state,style="CardMuted.TLabel")
        self.edit_label.pack(side="right")
        self.times_frame=ttk.Frame(self.controls,style="Surface.TFrame")
        self.times_frame.pack(fill="x",pady=(8,12))
        self.timevars=[]; self.time_widgets=[]
        for i,phase in enumerate(PHASES):
            var=tk.StringVar(value=self.settings.schedule.times[i])
            self.timevars.append(var)
            label=ttk.Label(self.times_frame,text=LABELS[phase],style="CardMuted.TLabel",font=("Segoe UI",9))
            entry=ttk.Entry(self.times_frame,textvariable=var,width=6)
            self.time_widgets.append((label,entry))
        self.enabled=tk.BooleanVar(value=self.settings.automatic)
        self.options=ttk.Frame(self.controls,style="Surface.TFrame")
        self.options.pack(fill="x",pady=(6,12))
        self.auto_button=ttk.Checkbutton(self.options,text="Cambio automático",variable=self.enabled,style="Card.TCheckbutton")
        self.display_var=tk.StringVar(value=DISPLAY_LABELS[self.settings.display_mode])
        self.monitor_button=ttk.Button(self.options,text="Pantallas",command=self.inspect_displays,style="Monitor.TButton")
        self.display_choice=ttk.Combobox(self.options,textvariable=self.display_var,state="readonly",width=12,values=list(DISPLAY_LABELS.values()))
        self.display_choice.bind("<<ComboboxSelected>>",lambda _:self.show_preview())
        self.startup_var=tk.BooleanVar(value=False)
        self.startup_button=ttk.Checkbutton(self.options,text="Iniciar con Windows",variable=self.startup_var,command=self.toggle_startup,state="disabled",style="Card.TCheckbutton")
        self.refresh_startup()
        self.actions=ttk.Frame(self.controls,style="Surface.TFrame")
        self.actions.pack(fill="x",pady=(9,0))
        self.action_buttons=[]
        for title,cmd in (("Guardar cambios",self.save),("Aplicar fase actual",self.apply),("Pausar",self.pause),("Tema original",self.reset_theme)):
            self.action_buttons.append(ttk.Button(self.actions,text=title,command=cmd,style="Accent.TButton" if title=="Guardar cambios" else "Compact.TButton"))
        self._edit_traces=[(variable,variable.trace_add("write",self.update_edit_state))
                           for variable in (self.theme_var,self.enabled,self.display_var,*self.timevars)]
        self.show_page("home")
        self.backup_status=tk.StringVar(value="Respaldo automático: pendiente")
        self.backup_label=ttk.Label(panel,textvariable=self.backup_status,wraplength=590,style="Muted.TLabel",font=("Segoe UI",9))
        self.backup_label.grid(row=4,column=0,sticky="ew",pady=(5,0))
        self.status_label=ttk.Label(panel,textvariable=self.status,wraplength=590,font=("Segoe UI",9))
        self.status_label.grid(row=5,column=0,sticky="ew")
        window.bind("<Configure>",self.resize_preview,add="+")
        self.preview.bind("<Configure>",self.resize_preview,add="+")
        for widget in (window,self.preview):
            widget.bind("<Map>",self.preview_visibility_event,add="+")
            widget.bind("<Unmap>",self.preview_visibility_event,add="+")
        self.show_preview()
        self.update_live()
        if initial_backup is not None:
            self.backup_status.set(initial_backup)
        elif (self.root/"settings.json").exists() or (self.root/"themes").exists():
            if self._startup_preparing:
                # The active profile and gallery were already verified. The
                # optional automatic generation must not delay first paint.
                self._startup_backup_deferred=True
                self.backup_status.set("Respaldo automático: pendiente tras el inicio.")
            else:
                self.backup_after_change()
        else:
            self.backup_status.set("Respaldo automático: aún no hay datos personalizados.")
        if not self._startup_preparing:
            self.start_runtime()
        else:
            self._archive_ready=True

    def start_runtime(self):
        """Start native/session work only once, after foreground presentation."""
        if self._runtime_started or self._startup_preparing or self.closing or self._exit_pending:
            return
        self._runtime_started=True
        if self.tray is not None:
            try:
                self.tray.start()
                self._tray_after=self.window.after(100,self.poll_tray)
            except ERRORS as exc:
                self.show()
                self.status.set("Bandeja no disponible: "+str(exc))
        if self.activation is not None:
            self._activation_after=self.window.after(200,self.poll_activation)
        if self.timer_enabled:
            self.tick()
        self._archive_ready=True
        if self._startup_backup_deferred:
            self._startup_backup_deferred=False
            self.backup_after_change()
        if self.timer_enabled:
            self.updates.maybe_auto()

    def prepare_startup_surface(self):
        """Allocate actual mapped controls with the dashboard fully transparent.

        A withdrawn Canvas does not allocate its native window items. Keep the
        independent splash visible until the real geometry and preview exist.
        """
        if not self._startup_preparing:
            raise RuntimeError("La interfaz ya está preparada.")
        self.window.title("ShiftMe — preparación")
        if os.name=="nt":
            self.window.update_idletasks()
            # Do not switch the real dashboard to a layered window. The
            # splash is independent, and the dashboard is still composed.
            self._startup_cloaked=cloak_dashboard(self.window,True)
        else:
            self.window.attributes("-alpha",0.0)
        self.window.deiconify()
        if os.name=="nt":
            # Tk can create its native wrapper on first Map. Rebind the
            # cloak to the actual wrapper without using alpha transparency.
            self._startup_cloaked=cloak_dashboard(self.window,True)
        # Windows may deliver native Map/Configure after the initial idle
        # flush. Wait only for real allocated geometry, while cloaked if supported.
        # The normal fast path never waits or pumps arbitrary events.
        from time import monotonic
        deadline=monotonic()+2
        while True:
            self.window.update_idletasks()
            if self._home_layout_after is not None:
                self.window.after_cancel(self._home_layout_after)
            self._apply_home_layout()
            self.window.update_idletasks()
            if (self.preview.winfo_ismapped() and
                    min(self.preview.winfo_width(),self.preview.winfo_height())>=12 and
                    all(button.winfo_ismapped() for button in self.phase_buttons.values())):
                break
            if monotonic()>=deadline:
                raise RuntimeError("No se pudo preparar la vista inicial.")
            self.window.update()
            if self.closing or self._exit_pending:
                raise PreviewCancelled("Inicio cancelado.")
            self.window.after(10)
        self._preview_width=max(1,min(1350,self.preview.winfo_width()-4))
        self._preview_height=max(1,min(660,self.preview.winfo_height()-4))
        phase=next(k for k,v in LABELS.items() if v==self.preview_phase.get())
        mode=self.selected_display()
        size=None if os.name=="nt" or mode in ALL_MODES else tuple(self.display.size())
        probe=self.monitor_display.monitors if mode in ALL_MODES and self.monitor_display else None
        return PreviewRequest(self.selected_theme(),phase,mode,size,self._preview_height,probe,self._preview_width)

    def reveal_startup_surface(self,request,frame):
        """Expose the fully allocated dashboard, with a frame or explicit error."""
        if not self._startup_preparing:
            raise RuntimeError("La interfaz ya está visible.")
        lane=self._preview_lifecycle
        if isinstance(frame,Exception):
            self.photo=None
            self.preview.message("Sin vista previa: "+str(frame)[:100])
        else:
            self.photo=tk.PhotoImage(master=self.window,data=frame,format="PPM")
            self.preview.display(self.photo)
            lane.rendered=PreviewKey(request.theme,request.phase,request.mode,request.size,
                                     request.width,request.height,lane.revision)
        self.window.update_idletasks()
        if self._repaint_after is not None:
            self.window.after_cancel(self._repaint_after)
        self._repaint_visible_window()
        self.window.update_idletasks()
        self._startup_preparing=False
        if os.name=="nt":
            flush_compositor()
            # Always release our own cloak, even if its earlier readback
            # was unavailable. Never strand a successfully cloaked window.
            revealed=cloak_dashboard(self.window,False)
            if self._startup_cloaked and not revealed:
                raise RuntimeError("No se pudo mostrar el escritorio de ShiftMe.")
            self._startup_cloaked=False
        else:
            self.window.attributes("-alpha",1.0)
        self.window.title("ShiftMe")
        self.window.lift()
        self._repaint_visible_window()
        self.window.update_idletasks()
        self._schedule_preview_visibility()

    def show_page(self,page):
        """Navigation is presentation only: never commits or applies a theme."""
        if page not in self.page_buttons:
            raise ValueError("Página desconocida")
        if getattr(self,"page",None)==page:
            return
        previous=getattr(self,"page",None)
        self.page=page
        target=self.library_page if page=="library" else self.home_page
        # Home and schedule share their outer workspace. Never unmap that
        # parent (or remap every child) merely to change the inner card.
        if previous is None or (previous=="library")!=(page=="library"):
            other=self.home_page if page=="library" else self.library_page
            other.grid_remove()
            target.grid(row=0,column=0,sticky="nsew")
        self.layout_workspace(self._wide)
        if page=="home":
            self._schedule_home_layout()
        self._schedule_native_repaint()
        if hasattr(self,"preview"):
            self._schedule_preview_visibility()
        for key,button in self.page_buttons.items():
            button.state(["selected" if key==page else "!selected"])

    def navigate_shortcut(self,event):
        """Navigate by physical number-row key without depending on Ctrl keysyms."""
        key=str(getattr(event,"keysym","")).lower()
        code=getattr(event,"keycode",None)
        # Tk reports the shifted symbol (e.g. @ for Ctrl+2) on some
        # Windows keyboard layouts; the physical VK code is the fallback.
        pages={"1":"home","exclam":"home","!":"home",
               "2":"schedule","at":"schedule","@":"schedule",
               "3":"library","numbersign":"library","#":"library"}
        page=pages.get(key) or {49:"home",50:"schedule",51:"library"}.get(code)
        if page is None:
            return None
        self.show_page(page)
        return "break"

    def update_edit_state(self,*_):
        """Display staged preference state without persisting it."""
        try:
            dirty=self.proposed()!=self._saved_settings or self._schedule_migration
            text="Sin guardar" if dirty else "Guardado" if (self.root/"settings.json").exists() else "Predeterminado"
            style="PhaseTitle.TLabel" if dirty else "CardMuted.TLabel"
        except ERRORS:
            text="Revisa horario"
            style="PhaseTitle.TLabel"
        if self.edit_label.cget("style")!=style:
            self.edit_label.configure(style=style)
        if self.edit_state.get()!=text:
            self.edit_state.set(text)

    def focus_gallery(self):
        self.show_page("home")
        self.gallery.focus_set()

    def build_library_page(self):
        """Group operations by purpose instead of exposing a flat action wall."""
        heading=ttk.Frame(self.library_page,style="Card.TFrame",padding=(12,8))
        heading.grid(row=0,column=0,columnspan=2,sticky="ew",pady=(0,7))
        ttk.Label(heading,text="Tu biblioteca",style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(heading,textvariable=self.health,style="CardMuted.TLabel").pack(anchor="w",pady=(3,0))
        ttk.Label(heading,textvariable=self.theme_var,style="PhaseTitle.TLabel").pack(anchor="w",pady=(3,0))
        self.library_actions={}
        groups=(
            ("Colecciones personales",(
                ("Nueva colección",self.import_custom),("Duplicar colección",self.duplicate_theme),
                ("Agregar colección extra",self.add_portable_collection),
                ("Compartir colección",self.share_collection),("Compartir lote ZIP",self.share_lot))),
            ("Copias y restauración",(
                ("Exportar tema y ajustes",self.export),("Importar respaldo",self.import_backup),
                ("Exportar biblioteca",self.export_all),("Importar biblioteca",self.import_all),
                ("Verificar respaldo",self.verify_portable_backup))),
            ("Mantenimiento",(
                ("Diagnóstico",self.runtime_diagnostics),("Recuperar copia",self.recover_theme))),
        )
        for i,(title,actions) in enumerate(groups):
            card=ttk.Frame(self.library_page,style="Card.TFrame",padding=(12,8))
            card.grid(row=1+i//2,column=i%2,columnspan=2 if i==2 else 1,
                      sticky="nsew",padx=(0,5) if i==0 else (5,0) if i==1 else 0,pady=(0,7))
            ttk.Label(card,text=title,style="CardTitle.TLabel").pack(anchor="w",pady=(0,5))
            buttons=ttk.Frame(card,style="Surface.TFrame")
            buttons.pack(fill="x")
            for label,command in actions:
                button=ttk.Button(buttons,text=label,command=command,style="Library.TButton")
                if i==2:
                    button.pack(side="left",fill="x",expand=True,padx=(0,6))
                else:
                    button.pack(fill="x",pady=(0,3))
                self.library_actions[label]=button
        self.verify_backup_button=self.library_actions["Verificar respaldo"]
        self.diagnostics_button=self.library_actions["Diagnóstico"]
        self.recover_button=self.library_actions["Recuperar copia"]
        self.recover_button.state(["disabled"])

    @contextmanager
    def archive_scope(self,*,safety_pause=False):
        """Single owner of profile-changing UI journeys, including deferred pause.

        Keep the scope owned through the final safety-pause write. Automatic
        generation requests are coalesced in a separate background lane.
        Nested Tk event loops may process pause/quit, but cannot start another
        writer or resume the automation before the scope has settled.
        """
        if self._archive_active or (self._exit_pending and not safety_pause):
            yield False
            return
        self._archive_active=True
        if self._warm_context is not None:
            self._preview_job.cancel()
        self._archive_quit=False
        self._archive_pause=False
        try:
            yield True
        finally:
            try:
                if self._archive_pause:
                    if self.settings.automatic:
                        self._pause_session()
                    self._persist_pause_in_scope()
            finally:
                closing=self._archive_quit
                self._archive_active=False
                self._archive_job=None
                self._archive_quit=False
                self._archive_pause=False
                self._start_backup()
                self._schedule_warmup()
                if closing and not self.closing:
                    self.window.after(1,self.quit)

    def _persist_pause_in_scope(self):
        """Publish the latest paused profile, without re-entering ownership."""
        try:
            root,new,expected=self.root,self.settings,self._saved_settings
            if new.automatic:
                raise ValueError("Safety pause requires disabled automation")
            # Do not rotate backups again if another pause already persisted.
            if new!=expected or not (root/"settings.json").exists():
                self.run_archive_job(lambda _:save_settings(root,new,expected=expected),
                    heading="Guardando pausa",note="La automatización ya está pausada en esta sesión.")
                self._saved_settings=new
                self._schedule_migration=False
                self.backup_after_change()
            suffix=" Una aplicación ya iniciada puede terminar." if self._apply_job.busy and self._apply_job.gate.started else ""
            self.status.set("Automatización pausada."+suffix)
            self.update_edit_state()
        except ERRORS as exc:
            self.status.set("Pausado en esta sesión; no se guardó: "+str(exc))

    def run_archive_job(self,operation,*,heading=None,note=None,cancellable=False):
        if not self._archive_active or self._archive_job is not None:
            raise RuntimeError("Ya hay una operación de respaldo en curso.")
        job=PreviewJob(operation,cancellable=cancellable)
        self._archive_job=job
        try:
            if heading is None:
                return wait_preview(self.window,job)
            def report_hidden(label,done,total,changed):
                self.backup_status.set(f"{label}: {done}/{total}")
            return wait_preview(self.window,job,title="Operación de respaldo ShiftMe",
                                heading=heading,note=note or "Espera a que termine la operación verificada.",
                                on_progress=report_hidden)
        finally:
            self._archive_job=None

    def backup_after_change(self):
        if not self._archive_ready:
            # Startup recovery/initial profile verification retains its
            # existing explicit startup gate.
            try:
                count,damaged=create_generation(self.root)
                self._show_backup_result(count,damaged)
            except ERRORS as exc:
                self.backup_status.set("Datos guardados; respaldo pendiente: "+str(exc))
            return
        self._backup_lane.request()
        self.backup_status.set("Datos guardados; respaldo automático pendiente…")
        self._start_backup()
        self._ensure_worker_poll()

    def _show_backup_result(self,count,damaged):
        self.backup_status.set(f"Respaldo automático: {count}/2 generaciones verificadas; {damaged} dañadas conservadas.")

    def _start_backup(self):
        if self.closing or self._archive_active or not self._archive_ready:
            return
        if self._backup_lane.start():
            if self._warm_context is not None:
                self._preview_job.cancel()
            self._backup_progress.reset()
            self.backup_status.set("Datos guardados; verificando respaldo automático…")
            self._ensure_worker_poll()

    def _poll_backup(self):
        outcome=self._backup_lane.poll()
        if outcome is not None and outcome.revision==self._backup_lane.requested:
            if outcome.success:
                self._show_backup_result(*outcome.value)
            else:
                self.backup_status.set("Datos guardados; respaldo pendiente: "+str(outcome.value))
        self._start_backup()
        progress=self._backup_lane.progress()
        if progress is not None:
            label,done,total,_=progress
            text=self._backup_progress.offer(f"Datos guardados; respaldo: {label} ({done}/{total})")
            if text is not None and self.backup_status.get()!=text:
                self.backup_status.set(text)

    def refresh_gallery(self,selected=None,*,snapshot=None):
        if snapshot is None:
            root=self.root
            if not self._archive_ready:
                snapshot=gallery_snapshot(root)
            elif self._archive_active:
                snapshot=self.run_archive_job(lambda p:gallery_snapshot(root,p),heading="Verificando galería")
            else:
                with self.archive_scope() as entered:
                    if not entered:
                        return
                    snapshot=self.run_archive_job(lambda p:gallery_snapshot(root,p),heading="Verificando galería")
        themes,damaged=snapshot.themes,snapshot.damaged
        self.damaged=damaged
        if snapshot.usage is None:
            usage="Capacidad no verificable"
        else:
            count,total=snapshot.usage
            usage=f"{count}/{MAX_THEMES} colecciones · {total/1048576:.1f} MiB"
        rows=[]
        if included_root().is_dir():
            try:
                rows=included_receipt(included_root())
            except ERRORS:
                usage="Catálogo incluido no disponible · "+usage
        count=len(rows)
        self.worlds_button.configure(state="normal" if count else "disabled")
        self.health.set((f"{count} incluidas · " if count else "")+usage.replace("colecciones","guardadas")+(f" · {len(damaged)} dañadas" if damaged else ""))
        self.recover_button.configure(state="normal" if damaged else "disabled")
        self.choices=gallery_choices(self.root,themes,rows)
        target=selected or self.settings.theme
        if target not in self.choices.values():
            self.choices["Tema no disponible ["+target[:8]+"]"]=target
        self.gallery.configure(values=list(self.choices))
        self.theme_var.set(next(k for k,v in self.choices.items() if v==target))
        self._last_gallery_id=target

    def _world_browser_closed(self,browser):
        if self.world_browser is browser:self.world_browser=None

    def _select_world(self,filename):
        try:
            row=next(r for r in included_receipt(included_root()) if r["file"]==filename)
            label=row["name"]+" · Incluida"
            if label not in self.choices:raise ValueError("La colección ya no está disponible.")
            self.theme_var.set(label)
            self.choose_gallery_theme()
        except ERRORS as exc:
            self.status.set("No se pudo elegir la colección: "+str(exc))

    def open_worlds(self):
        if self.closing or self._archive_active or self._exit_pending or self.theme_editor is not None:return
        self.show_page("home")
        if self.world_browser is not None and not self.world_browser.closed:
            self.world_browser.present()
            return
        try:
            root=included_root()
            self.world_browser=WorldBrowser(self.window,root,included_receipt(root),self._select_world,self._world_browser_closed)
        except ERRORS as exc:
            self.status.set("No se pudo abrir los mundos incluidos: "+str(exc))

    def choose_gallery_theme(self,event=None):
        chosen=self.selected_theme()
        if not chosen.startswith("included:"):
            self._last_gallery_id=chosen
            self.show_preview()
            return
        previous=getattr(self,"_last_gallery_id",self.settings.theme)
        self.theme_var.set(next(k for k,v in self.choices.items() if v==previous))
        if self._archive_active or self._exit_pending or self.theme_editor is not None:
            self.status.set("Termina la operación actual antes de elegir otra colección.")
            return
        with self.archive_scope() as entered:
            if not entered: return
            try:
                selection=self.run_archive_job(lambda p:inspect_included_one(chosen.split(":",1)[1],progress=p),
                    heading="Preparando colección instalada",note="Verificando las seis imágenes incluidas.",cancellable=True)
                if self._archive_quit: return
                root,expected=self.root,self._saved_settings
                result=self.run_archive_job(lambda p:add_selection(root,selection,expected,progress=p),
                    heading="Preparando fondos",note="No se cambia el fondo activo ni el horario.")[0]
                if result.added: self.backup_after_change()
                if not self._archive_quit:
                    self.refresh_gallery(result.ident)
                    self.show_preview()
                    self.status.set("Colección incluida preparada. Aplica la vista o guarda para activar.")
            except PreviewCancelled:
                self.status.set("Preparación cancelada; colección anterior conservada.")
            except PartialCollectionImport as exc:
                self.backup_after_change()
                self.status.set("Preparación parcial: "+str(exc))
                if not self._archive_quit: self.refresh_gallery(previous)
            except ERRORS as exc:
                self.status.set("No se pudo preparar la colección incluida: "+str(exc))

    def selected_theme(self):
        return self.choices[self.theme_var.get()]

    def display_size(self):
        return self.display.size()

    def selected_display(self):
        return next(k for k,v in DISPLAY_LABELS.items() if v==self.display_var.get())

    def monitor_report(self):
        if self.monitor_display is None:
            return None
        if self._apply_job.busy or self._geometry_job.busy:
            raise RuntimeError("Termina la operación de pantalla actual antes de consultar.")
        monitor=self.monitor_display
        with self.archive_scope() as entered:
            if not entered:
                raise RuntimeError("Otra operación de perfil está activa.")
            return self.run_archive_job(lambda _:monitor.diagnostics(),
                heading="Consultando pantallas",note="Solo lectura: no se modifica el escritorio.",cancellable=True)

    def inspect_displays(self):
        try:
            report=self.monitor_report()
            if self._exit_pending:
                return
            if report is None:
                raise ValueError("Detección por monitor no disponible en este entorno.")
            lines=[f"Pantalla {i}: {m['width']} × {m['height']} · posición {m['x']}, {m['y']}"
                   for i,m in enumerate(report["screens"],1)]
            labels={"ready":"Compatible: fondos estáticos restaurables.",
                    "not-static":"No compatible: fondo no estático o sesión remota.",
                    "unsupported-position":"Elige Expandir, Ajustar o Rellenar en Windows.",
                    "not-restorable":"No compatible: no se puede restaurar el fondo previo."}
            text="\n".join(lines)+"\n\n"+labels[report["per_monitor"]]+"\n\nNo se cambió ningún fondo ni ajuste de Windows."
            messagebox.showinfo("Pantallas detectadas",text,parent=self.window)
        except PreviewCancelled:
            return
        except ERRORS as exc:
            if not self._exit_pending:
                messagebox.showerror("Pantallas",str(exc),parent=self.window)

    def runtime_diagnostics(self):
        if self.closing or self._archive_active:
            return
        try:
            monitors=self.monitor_report()
        except ERRORS:
            monitors=None
        if self._exit_pending:
            return
        try:
            startup=self.startup.state() if self.startup is not None else "unavailable"
        except ERRORS:
            startup="unavailable"
        report=self.journal.snapshot(self.settings,startup=startup,tray=self.tray_ready,monitors=monitors)
        # User-controlled export only; no background file or network activity.
        text=(f"Eventos observados: {len(report['events'])} · anteriores omitidos: {report['dropped_events']}\n"
              f"Inicio con Windows: {startup} · bandeja: {'lista' if self.tray_ready else 'no disponible'}\n"
              f"Pantallas: {len(monitors['screens']) if monitors else 'no verificables'}\n\n"
              "El informe JSON contiene fechas, estados y geometría, sin nombres, rutas, IDs de pantallas ni imágenes. "
              "No demuestra por sí mismo un inicio de sesión o suspensión físicos. ¿Exportar?")
        if not messagebox.askyesno("Diagnóstico local de sesión",text,parent=self.window):
            return
        path=filedialog.asksaveasfilename(parent=self.window,title="Exportar diagnóstico local",
            defaultextension=".json",filetypes=[("Informe JSON","*.json")],initialfile="ShiftMe-diagnostico.json")
        if not path:
            return
        try:
            export_report(self.root,path,report)
            self.status.set("Diagnóstico local exportado; no se envió ningún dato.")
        except ERRORS as exc:
            messagebox.showerror("Diagnóstico no exportado",str(exc),parent=self.window)

    def _invalidate_wallpaper(self):
        self._wallpaper_epoch+=1
        self._apply_job.cancel()
        self._geometry_job.cancel()
        self.scheduler.reset()

    def reconcile_display(self):
        if self.settings.automatic:
            self._invalidate_wallpaper()
        self._display_size=None

    def _ensure_worker_poll(self):
        if self._worker_after is None and not self.closing:
            self._worker_after=self.window.after(40,self._poll_workers)

    def _start_preview(self):
        if self._preview_job.busy or self._preview_pending is None or self._exit_pending or not self._preview_lifecycle.visible:
            return
        generation,request=self._preview_pending
        self._preview_pending=None
        self._preview_active_generation=generation
        root=self.root
        self._preview_job.submit(lambda gate:render_preview(root,request,gate))
        self._ensure_worker_poll()

    def _plan_warmup(self):
        """Prepare the other five phases only after a real visible preview."""
        frame=self._preview_lifecycle.rendered
        if frame is None or frame.theme=="horizon":
            self._warm_key=None
            self._warm_remaining=[]
            return
        key=(frame.theme,preview_cache_side(frame),frame.revision)
        if key!=self._warm_key:
            self._warm_key=key
            self._warm_remaining=[phase for phase in PHASES if phase!=frame.phase]
        elif frame.phase in self._warm_remaining:
            self._warm_remaining.remove(frame.phase)
        self._schedule_warmup()

    def _warm_available(self):
        return (not self.closing and not self._exit_pending and not self._startup_preparing
                and self._preview_lifecycle.visible and self.page=="home"
                and self._warm_key is not None and bool(self._warm_remaining)
                and not self._preview_job.busy and self._preview_pending is None
                and not self._apply_job.busy and not self._geometry_job.busy
                and not self._archive_active and not self._backup_lane.outstanding)

    def _schedule_warmup(self):
        if self._warm_after is None and self._warm_available():
            # Yield the lane to interactive preview/native work. One phase
            # per task, no queue of decoded originals or PhotoImages.
            self._warm_after=self.window.after(150,self._warm_next)

    def _warm_next(self):
        self._warm_after=None
        if not self._warm_available():
            return
        frame=self._preview_lifecycle.rendered
        if frame is None or (frame.theme,preview_cache_side(frame),frame.revision)!=self._warm_key:
            return
        theme,side,_=self._warm_key
        phase=self._warm_remaining.pop(0)
        self._warm_context=(self._warm_key,phase)
        root=self.root
        self._preview_job.submit(lambda gate:warm_phase(root,theme,phase,gate.check,side=side))
        self._ensure_worker_poll()

    def _finish_warmup(self,result):
        key,phase=self._warm_context
        self._warm_context=None
        if key!=self._warm_key or self._exit_pending:
            return
        if result.cancelled:
            if phase not in self._warm_remaining:
                self._warm_remaining.append(phase)
        elif result.error is not None or result.value is False:
            # Legacy, unavailable or damaged sources are not repeatedly read.
            self._warm_remaining.clear()

    def _submit_wallpaper(self,settings,phase,kind,plan=None):
        if self.closing or self._exit_pending or self._archive_active or self._apply_job.busy:
            return False
        if self._warm_context is not None:
            self._preview_job.cancel()
        # The detached display adapter owns primary geometry resolution.
        request=ApplyRequest(settings,phase,self._saved_settings,automatic=kind=="timer")
        root,display,monitor=self.root,self.display,self.monitor_display
        self._geometry_job.cancel()
        self._apply_context=(self._wallpaper_epoch,request,kind,plan)
        # Announce work before the worker can write. Keep the busy title
        # through Windows confirmation and the final UI settlement.
        self.window.title("ShiftMe — Aplicando fondo…")
        try:
            self._apply_job.submit(lambda gate:apply_request(root,display,monitor,request,gate))
        except Exception:
            self._apply_context=None
            self.window.title("ShiftMe")
            raise
        self.status.set("Preparando fondo: "+LABELS[phase]+"…")
        self._ensure_worker_poll()
        return True

    def _finish_wallpaper(self,outcome):
        epoch,request,kind,plan=self._apply_context
        self._apply_context=None
        state,phase=request.settings,request.phase
        current=epoch==self._wallpaper_epoch
        if outcome.cancelled:
            if current and kind=="timer":
                self.scheduler.reset()
                self.status.set("La fase cambió durante la preparación; se comprobará la actual.")
            return
        if isinstance(outcome.error,CONFLICTS):
            # A display-change notification may already have invalidated the
            # epoch. A new timer must still not undo an external selection.
            self.journal.record("desktop-conflict",state,phase_override=phase)
            if self.settings.automatic or self._saved_settings.automatic:
                self.pause(safety=True)
            warning="El escritorio cambió o Windows no confirmó el fondo. Revisa las pantallas antes de reactivar."
            if self._saved_settings.automatic:
                warning+=" La pausa solo está activa en esta sesión."
            else:
                warning+=" Automatización pausada."
            self.status.set(warning)
            return
        if kind=="timer":
            result=self.scheduler.settle(plan,outcome.error) if current else None
            if outcome.error is None:
                event="timer-reconciled" if plan.gap else "timer-applied"
                self.journal.record(event,state,phase_override=phase)
                if current:
                    self.status.set(("Fondo reconciliado: " if plan.gap else "Fondo actualizado: ")+LABELS[phase])
            else:
                self.journal.record("timer-retry" if current else "timer-error",state,phase_override=phase)
                if current and result is not None:
                    self.status.set(f"Cambio pendiente; reintento en {result.retry_seconds} s: {result.error}")
        else:
            event=kind+("-applied" if outcome.error is None else "-failed")
            self.journal.record(event,state,phase_override=phase)
            if current:
                if outcome.error is not None:
                    self.status.set("No se pudo aplicar: "+str(outcome.error))
                elif kind=="preview":
                    self.status.set("Vista aplicada: "+LABELS[phase]+". Preferencias sin cambios.")
                else:
                    # A confirmed manual current-phase apply can satisfy the
                    # next automatic tick, but never a stale or paused intent.
                    if state.automatic:
                        self.scheduler.last=(state.theme,phase)
                    self.status.set("Fondo actual aplicado.")
        if not current and outcome.mutated and not self._exit_pending:
            # A pause cannot undo a transaction that already crossed its
            # first OS write. Its actual completion is reported, not hidden.
            prefix="Automatización pausada. " if not self.settings.automatic else "Preferencias cambiadas. "
            self.status.set(prefix+("La operación anterior terminó." if outcome.error is None else
                "La operación anterior falló; comprueba el escritorio: "+str(outcome.error)))

    def _poll_workers(self):
        self._worker_after=None
        if self.closing:
            return
        result=self._apply_job.poll()
        if result is not None:
            try:
                self._finish_wallpaper(result)
            finally:
                if not self.closing and not self._apply_job.busy:
                    self.window.title("ShiftMe")
        result=self._preview_job.poll()
        if result is not None and self._warm_context is not None:
            self._finish_warmup(result)
        elif result is not None and not self._exit_pending and self._preview_lifecycle.finish(self._preview_active_generation,not result.cancelled and result.error is None):
            if result.error is not None:
                self.preview.message("Sin vista previa: "+str(result.error)[:100])
                self.photo=None
                self._preview_lifecycle.rendered=None
            elif not result.cancelled:
                self.photo=tk.PhotoImage(master=self.window,data=result.value,format="PPM")
                self.preview.display(self.photo)
                self._plan_warmup()
        result=self._geometry_job.poll()
        if result is not None:
            self._finish_geometry(result)
        self._start_preview()
        self._poll_backup()
        self._schedule_warmup()
        if self._exit_pending and not self._archive_active and not self._workers_busy():
            self.window.after_idle(self.quit)
        elif self._workers_busy():
            self._ensure_worker_poll()

    def _workers_busy(self):
        return (self._apply_job.busy or self._preview_job.busy or self._geometry_job.busy
                or self._backup_lane.outstanding)

    def _start_geometry(self):
        if self._geometry_job.busy:
            return
        mode=self.settings.display_mode
        monitor,primary=self.monitor_display,self.display.size
        self._geometry_context=(self._wallpaper_epoch,mode)
        def probe(gate):
            gate.check()
            size=monitor.monitors() if mode in ALL_MODES and monitor is not None else tuple(primary())
            gate.check()
            return size
        self._geometry_job.submit(probe)
        self._ensure_worker_poll()

    def _finish_geometry(self,outcome):
        epoch,mode=self._geometry_context
        self._geometry_context=None
        if self._exit_pending or outcome.cancelled or epoch!=self._wallpaper_epoch or mode!=self.settings.display_mode:
            return
        if outcome.error is not None:
            self.journal.record("timer-error",self.settings)
            self.status.set("Pantallas no verificables: "+str(outcome.error))
            return
        size=outcome.value
        if self._display_size is not None and size!=self._display_size:
            self.journal.record("geometry-change",self.settings)
            self.reconcile_display()
            self.show_preview(force=True)
        self._display_size=size
        self._plan_timer(datetime.now())

    def select_phase(self,phase):
        self.follow_current=False
        self.preview_phase.set(LABELS[phase])
        # Selection changes the preview key, not the collection revision.
        # Preserve the already-warmed phase plan and reuse a selected frame.
        self.show_preview()

    def follow_phase(self):
        self.follow_current=True
        self.preview_phase.set(LABELS[self.settings.schedule.phase(datetime.now())])
        self.show_preview()

    def apply_preview_phase(self):
        """Queue one explicit paused audition; True means accepted, not applied."""
        if self.closing or self._archive_active or self._exit_pending or self.theme_editor is not None or self._manual_pending or self._apply_job.busy:
            return False
        if self.settings.automatic or self._saved_settings.automatic:
            self.status.set("Pausa y guarda la automatización antes de aplicar una vista.")
            return False
        try:
            theme=self.selected_theme()
            mode=self.selected_display()
            phase=next(k for k,v in LABELS.items() if v==self.preview_phase.get())
            observed=replace(self.settings,theme=theme,display_mode=mode,automatic=False)
            self._invalidate_wallpaper()
            return self._submit_wallpaper(observed,phase,"preview")
        except ERRORS as exc:
            self.status.set("No se pudo preparar la vista: "+str(exc))
            return False

    def layout_workspace(self,wide):
        """Same widgets and staged settings, distinct workspaces at every size."""
        self._wide=wide
        self.workspace.columnconfigure(0,weight=1)
        self.workspace.columnconfigure(1,weight=0)
        if self.page=="schedule":
            self.hero.grid_remove()
            self.controls.grid(row=0,column=0,sticky="nsew",pady=(0,8))
        elif self.page=="home":
            self.controls.grid_remove()
            self.hero.grid(row=0,column=0,sticky="nsew",pady=(0,8))
        if self._layout_initialized:
            return
        self._layout_initialized=True
        for col in range(6): self.times_frame.columnconfigure(col,weight=0)
        for i,(label,entry) in enumerate(self.time_widgets):
            col=i%3; row=(i//3)*2
            self.times_frame.columnconfigure(col,weight=1)
            label.grid(row=row,column=col,sticky="w",pady=(9,3))
            entry.grid(row=row+1,column=col,sticky="ew",padx=(0,8),pady=(0,5))
        for child in (self.auto_button,self.monitor_button,self.display_choice,self.startup_button):
            child.grid_forget()
        self.options.columnconfigure(1,weight=1)
        self.auto_button.grid(row=0,column=0,sticky="w",pady=(3,8))
        self.startup_button.grid(row=0,column=1,sticky="w",pady=(3,8))
        self.monitor_button.grid(row=1,column=0,sticky="ew",padx=(0,8))
        self.display_choice.grid(row=1,column=1,sticky="ew")
        for col in range(5): self.actions.columnconfigure(col,weight=0)
        for i,button in enumerate(self.action_buttons):
            self.actions.columnconfigure(i%2,weight=1)
            button.grid(row=i//2,column=i%2,sticky="ew",padx=3,pady=4)

    def _schedule_home_layout(self,event=None):
        if self.closing or self._exit_pending or self._home_layout_after is not None:
            return
        self._home_layout_after=self.window.after_idle(self._apply_home_layout)

    def _apply_home_layout(self):
        self._home_layout_after=None
        if self.closing or self._exit_pending or self.page!="home" or not self.hero.winfo_ismapped():
            return
        width,height=self.hero.winfo_width(),self.hero.winfo_height()
        if min(width,height)<100:
            return
        def req(w):
            return w.winfo_reqwidth(),w.winfo_reqheight()
        phases=(*self.phase_buttons.values(),self.follow_button)
        metrics=(width,height,req(self.hero_title),req(self.preview_heading),
                 max(w.winfo_reqheight() for w in phases),req(self.hero_footer),
                 req(self.save_theme_button),req(self.apply_preview_button))
        geometry=home_geometry(*metrics)
        widgets={"heading":self.hero_title,"phase_title":self.preview_heading,"preview":self.preview,
                 "footer":self.hero_footer,"save":self.save_theme_button,"apply":self.apply_preview_button}
        changed=False
        for name,w in widgets.items():
            changed=self.hero.allocate(w,geometry[name]) or changed
        for w,box in zip(phases,geometry["phase_boxes"]):
            changed=self.hero.allocate(w,box) or changed
        if changed:
            self._schedule_native_repaint()

    def _schedule_native_repaint(self,*,immediate=False):
        if os.name!="nt" or self.closing or self._exit_pending or self._painting:
            return
        if self._repaint_after is not None:
            if not immediate:
                return
            self.window.after_cancel(self._repaint_after)
        # Restore must not wait for a trailing resize debounce. One idle
        # paint runs after the native Map/Configure geometry settles.
        self._repaint_after=(self.window.after_idle(self._repaint_visible_window) if immediate
                             else self.window.after(60,self._repaint_visible_window))

    def _repaint_visible_window(self):
        self._repaint_after=None
        if (self.closing or self._exit_pending or self._painting or
                self.window.state() in ("iconic","withdrawn")):
            return
        self._painting=True
        try:
            # Queue Tk display work first, then paint native HWNDs without
            # clearing all child backgrounds to black before their paint.
            pending=[self.window]
            while pending:
                widget=pending.pop()
                if not widget.winfo_ismapped():
                    continue
                widget.event_generate("<Expose>",when="now")
                pending.extend(child for child in widget.winfo_children()
                               if child.winfo_toplevel()==self.window)
            self.window.update_idletasks()
            invalidate_window_tree(self.window.winfo_id(),erase=False)
            self.window.update_idletasks()
        finally:
            self._painting=False

    def _schedule_preview_visibility(self):
        if self.closing or self._exit_pending or self._preview_visibility_after is not None:
            return
        self._preview_visibility_after=self.window.after_idle(self._sync_preview_visibility)

    def preview_visibility_event(self,event):
        if event.widget in (self.window,self.preview):
            self._schedule_preview_visibility()
            if event.widget is self.window and self.window.state() not in ("iconic","withdrawn"):
                self._schedule_native_repaint(immediate=True)

    def _sync_preview_visibility(self):
        self._preview_visibility_after=None
        if self.closing or self._exit_pending:
            return
        visible=(not self._startup_preparing and self.page=="home" and self.window.state() not in ("iconic","withdrawn")
                 and self.preview.winfo_ismapped())
        if not self._preview_lifecycle.visibility(visible):
            return
        if not visible:
            if self._preview_after is not None:
                self.window.after_cancel(self._preview_after)
                self._preview_after=None
            self._preview_pending=None
            self._preview_job.cancel()
            self._preview_generation=self._preview_lifecycle.generation
        else:
            self.show_preview()

    def resize_preview(self,event):
        if self.closing or self._exit_pending:
            return
        if event.widget is self.window:
            # The three workspaces no longer have separate narrow/wide layout
            # structures; avoid tearing down identical controls on restore.
            self._wide=event.width>=820
            if self._window_size!=(event.width,event.height):
                self._window_size=(event.width,event.height)
                self._schedule_home_layout()
                self._schedule_native_repaint()
            wrap=max(360,event.width-45)
            if wrap!=self._wrap_width:
                self._wrap_width=wrap
                self.backup_label.configure(wraplength=wrap)
                self.status_label.configure(wraplength=wrap)
            return
        if event.widget is not self.preview or min(event.width,event.height)<12:
            return
        width=max(1,min(1350,event.width-4))
        height=max(1,min(660,event.height-4))
        if (height,width)==(self._preview_height,self._preview_width):
            return
        self._preview_height,self._preview_width=height,width
        if not self._preview_lifecycle.visible:
            return
        if self._preview_after is not None:
            self.window.after_cancel(self._preview_after)
        self._preview_after=self.window.after(120,self._resize_done)

    def _resize_done(self):
        self._preview_after=None
        if not self.closing:
            self.show_preview()

    def show_preview(self,*,force=False):
        if self.closing or self._exit_pending:
            return
        lane=self._preview_lifecycle
        if force:
            lane.invalidate()
            self._preview_pending=None
            self._preview_job.cancel()
        try:
            phase=next(k for k,v in LABELS.items() if v==self.preview_phase.get())
            mode=self.selected_display()
            for key,button in self.phase_buttons.items():
                selected=(key==phase)
                if button.instate(["selected"])!=selected:
                    button.state(["selected" if selected else "!selected"])
            if self.follow_button.instate(["selected"])!=self.follow_current:
                self.follow_button.state(["selected" if self.follow_current else "!selected"])
            if not lane.visible or self.window.state() in ("iconic","withdrawn") or self.page!="home":
                return
            size=None if os.name=="nt" or mode in ALL_MODES else tuple(self.display.size())
            probe=self.monitor_display.monitors if mode in ALL_MODES and self.monitor_display else None
            request=PreviewRequest(self.selected_theme(),phase,mode,size,self._preview_height,probe,self._preview_width)
            key=PreviewKey(request.theme,phase,mode,size,request.width,request.height,lane.revision)
            action=lane.request(key)
            self._preview_generation=lane.generation
            if action=="pending":
                return
            if action=="reuse" and self._warm_context is not None:
                self._plan_warmup()
                return
            self._preview_job.cancel()
            self._preview_pending=None
            if action=="reuse":
                self._plan_warmup()
                return
            # A size-only refresh keeps the current image until replacement.
            # A new theme/phase/mode must never display the old image as verified.
            if lane.rendered is None or lane.rendered.content!=key.content:
                self.preview.message("Preparando vista…")
                self.photo=None
                lane.rendered=None
            self._preview_pending=(lane.generation,request)
            self._start_preview()
        except ERRORS as exc:
            lane.cancel()
            lane.rendered=None
            self._preview_pending=None
            self._preview_job.cancel()
            self.photo=None
            self.preview.message("Sin vista previa: "+str(exc)[:100])

    def proposed(self,theme=None):
        return Settings(Schedule(tuple(v.get() for v in self.timevars)),theme or self.selected_theme(),self.enabled.get(),self.selected_display())

    def commit(self,new):
        if self._archive_active or self._exit_pending:
            raise RuntimeError("Otra operación de perfil está activa.")
        root,expected=self.root,self._saved_settings
        changed=new!=expected or self._schedule_migration or not (root/"settings.json").exists()
        if new!=self.settings:
            self._invalidate_wallpaper()
        serial=self._pause_serial
        with self.archive_scope() as entered:
            if not entered:
                raise RuntimeError("Otra operación de perfil está activa.")
            # Validation and publication share the profile lock and happen off Tk.
            result=self.run_archive_job(lambda _:save_settings(root,new,expected=expected,
                validate_theme=True,write=changed),heading="Verificando preferencias",
                note="Se comprueba la colección completa antes de confirmar los ajustes.")
            self._saved_settings=result
            self._schedule_migration=False
            # A pause delivered through a nested GUI event loop wins over a
            # save/resume that started before it. Persist it before releasing
            # ownership; do not let the obsolete result re-enable automation.
            if serial!=self._pause_serial or self._archive_pause:
                self.settings=replace(result,automatic=False)
                self.enabled.set(False)
            else:
                self.settings=result
            if not self.settings.automatic:
                self._invalidate_wallpaper()
            self.update_live()
            if changed and not self._archive_pause:
                self.backup_after_change()
        return self.settings==new and serial==self._pause_serial

    def save(self):
        if self._archive_active or self._exit_pending:
            return False
        try:
            committed=self.commit(self.proposed())
            if committed:
                self.status.set("Preferencias guardadas.")
            return committed
        except ERRORS as exc:
            if not self._exit_pending:
                messagebox.showerror("ShiftMe",str(exc))
            return False

    def apply(self):
        if self._manual_pending or self._apply_job.busy or self._exit_pending or self._archive_active:
            self.status.set("Hay una operación en curso; espera a que termine.")
            return False
        self._manual_pending=True
        serial=self._pause_serial
        try:
            if self.save() and serial==self._pause_serial and not self._exit_pending:
                self._invalidate_wallpaper()
                return self._submit_wallpaper(self.settings,self.settings.schedule.phase(datetime.now()),"manual")
            return False
        except ERRORS as exc:
            self.status.set("No se pudo preparar el fondo: "+str(exc))
            return False
        finally:
            self._manual_pending=False

    def _pause_session(self):
        self.settings=replace(self.settings,automatic=False)
        self.enabled.set(False)
        self._invalidate_wallpaper()
        self.update_live()

    def pause(self,*,safety=False):
        if self.closing:
            return
        # Pause the session immediately, even with invalid unsaved edits or a
        # worker owning the profile. The owner publishes the deferred pause.
        self._pause_serial+=1
        self._pause_session()
        self.journal.record("pause",self.settings)
        if self._archive_active:
            self._archive_pause=True
            self.status.set("Pausado ahora; se guardará al terminar la operación.")
            return
        if self._exit_pending and not safety:
            self.status.set("Pausado en esta sesión; cierre en curso.")
            return
        with self.archive_scope(safety_pause=safety) as entered:
            if entered:
                self._persist_pause_in_scope()

    def resume(self):
        if self._archive_active or self._exit_pending:
            self.status.set("Termina la operación de perfil antes de reactivar la automatización.")
            return
        try:
            committed=self.commit(replace(self.settings,automatic=True))
            self.enabled.set(self.settings.automatic)
            if committed and self.settings.automatic:
                self.journal.record("resume",self.settings)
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
        if getattr(self,"_archive_active",False):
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
        self._schedule_native_repaint(immediate=True)

    def poll_tray(self):
        if self.closing: return
        if self._tray_after is not None:
            try: self.window.after_cancel(self._tray_after)
            except tk.TclError: pass
            self._tray_after=None
        # Arm the next pump before dispatch: a tray resume/pause may open
        # a nested Tk wait for a profile worker. Safety commands must still
        # be delivered during that wait, not sit in the native queue.
        self._tray_after=self.window.after(100,self.poll_tray)
        try:
            for _ in range(32):
                if self.closing or self._exit_pending:
                    return
                event,detail=self.tray.events.get_nowait()
                if event=="ready":
                    self.tray_ready=True
                    self.journal.record("tray-ready",self.settings)
                    self.hide_button.configure(state="normal")
                    if self.background_requested:
                        self.background_requested=False
                        self.hide()
                elif event in ("error","stopped"):
                    self.tray_ready=False
                    self.journal.record("tray-unavailable",self.settings)
                    self.background_requested=False
                    self.hide_button.configure(state="disabled")
                    self.show()
                    self.status.set("Bandeja no disponible: "+(detail or "se detuvo"))
                elif event in NATIVE_EVENTS:
                    self.queue_native_reconcile(event)
                elif event=="open": self.show()
                elif event=="pause": self.pause()
                elif event=="resume": self.resume()
                elif event=="quit":
                    self.quit()
                    if self.closing:
                        return
        except Empty:
            pass

    def queue_native_reconcile(self,event):
        if self.closing or self._exit_pending:
            return
        if self._native_batch.receive(event):
            # Fence stale work immediately; no new timer transaction begins
            # until the bounded batch settles. Further notifications share it.
            self.reconcile_display()
            self._native_after=self.window.after(BATCH_MS,self.flush_native_reconcile)

    def flush_native_reconcile(self):
        if self._native_after is not None:
            self.window.after_cancel(self._native_after)
            self._native_after=None
        events=self._native_batch.take()
        if not events or self.closing or self._exit_pending:
            return
        labels={"system-resume":"native-resume","session-unlock":"native-session-unlock",
                "display-change":"native-display-change"}
        for event in events:
            self.journal.record(labels[event],self.settings)
        if "system-resume" in events:
            self.updates.maybe_auto()
        if "display-change" in events or "session-unlock" in events:
            self.show_preview(force=True)
        if self.timer_enabled and self.settings.automatic and self._timer_after is not None:
            self.window.after_cancel(self._timer_after)
            self._timer_after=self.window.after_idle(self.tick)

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

    def install_update(self,release,*,download=False):
        if self.closing or self._archive_active or self._exit_pending or self.theme_editor is not None:
            return
        self.updates.close_dialog()
        completed=[]
        accepted=False
        try:
            # Keep profile ownership through both file dialogs, preparation
            # and final consent. A tray pause/quit can still revoke consent.
            with self.archive_scope() as entered:
                if not entered:
                    return
                source=None
                if not download:
                    source=filedialog.askopenfilename(parent=self.window,title="Selecciona el instalador oficial descargado",filetypes=[("Instalador Windows","*.exe")])
                    if not source:
                        return
                if self._archive_quit or self._archive_pause:
                    return
                backup=filedialog.asksaveasfilename(parent=self.window,title="Respaldo previo a la actualización",defaultextension=".shiftmelibrary",filetypes=[("Biblioteca ShiftMe","*.shiftmelibrary")],initialfile="ShiftMe-previo-actualizacion.shiftmelibrary")
                if not backup or self._archive_quit or self._archive_pause:
                    return
                action=("Se descargará el instalador oficial de GitHub ("+f"{release.asset_size/1048576:.1f} MiB). " if download else "")
                confirmed=messagebox.askyesno("Preparar actualización",action+"Se verificará la firma y se creará un respaldo completo. No se instalará nada todavía. ¿Continuar?",parent=self.window)
                if not confirmed or self._archive_quit or self._archive_pause:
                    return
                def prepare_worker(progress):
                    result=prepare_update(self.root,release,source,backup,progress=progress)
                    completed.append(result)
                    return result
                prepared=self.run_archive_job(prepare_worker,heading="Verificando actualización y respaldo",cancellable=True)
                if self._archive_quit or self._archive_pause or self._exit_pending:
                    return
                confirmed=messagebox.askyesno("Instalador verificado","El respaldo está guardado. ¿Cerrar ShiftMe y abrir el instalador interactivo?",parent=self.window)
                if not confirmed or self._archive_quit or self._archive_pause or self._exit_pending:
                    return
                accepted=True
            self.prepared_update=prepared
            self.quit()
        except PreviewCancelled:
            if not self.closing and not self._exit_pending:
                self.status.set("Preparación cancelada; no se ejecutó ningún instalador.")
        except Exception as exc:
            if not self.closing and not self._exit_pending:
                messagebox.showerror("Actualización no preparada",str(exc),parent=self.window)
        finally:
            if completed and not accepted:
                try:
                    discard_update(self.root,completed[-1])
                except (OSError,ValueError) as exc:
                    if not self.closing and not self._exit_pending:
                        self.status.set("No se ejecutó Setup; respaldo conservado. No se limpió el candidato: "+str(exc))

    def quit(self):
        if self.closing:
            return
        self._exit_pending=True
        if self._native_after is not None:
            self.window.after_cancel(self._native_after)
            self._native_after=None
        self._native_batch.take()
        self._invalidate_wallpaper()
        self._preview_lifecycle.cancel()
        self._preview_generation=self._preview_lifecycle.generation
        self._preview_pending=None
        self._preview_job.cancel()
        if getattr(self,"_archive_active",False):
            self._exit_pending=True
            self._archive_quit=True
            job=self._archive_job
            if job is not None:
                job.cancel()
            self.status.set("ShiftMe se cerrará al terminar la operación actual.")
            return
        self._start_backup()
        if self._workers_busy():
            self.status.set("ShiftMe se cerrará al terminar las operaciones iniciadas, incluido el respaldo.")
            self._ensure_worker_poll()
            return
        self.closing=True
        for pending in (self._tray_after,self._timer_after,self._activation_after,self._preview_after,self._preview_visibility_after,self._repaint_after,self._home_layout_after,self._worker_after,self._warm_after):
            if pending is not None:
                try: self.window.after_cancel(pending)
                except tk.TclError: pass
        self._tray_after=self._timer_after=self._activation_after=self._preview_after=self._preview_visibility_after=self._repaint_after=self._home_layout_after=self._worker_after=self._warm_after=None
        if self.tray is not None:
            self.tray.stop()
        self.updates.close()
        if self.about_dialog is not None:
            self.about_dialog.close()
        if self.world_browser is not None:
            self.world_browser.close()
        if self.theme_editor is not None:
            self.theme_editor.close()
        # Release Tcl variables/images on the GUI thread, before destroying Tk.
        self.preview.clear()
        self.photo=None
        self.product_header.configure(image="")
        self._product_icon=None
        self.window._shiftme_theme_images.clear()
        for variable,token in self._edit_traces:
            variable.trace_remove("write",token)
        self._edit_traces.clear()
        self.preview_phase.trace_remove("write",self._phase_layout_trace)
        del variable,token
        self.timevars.clear()
        for name in ("status","live","theme_var","preview_phase","enabled","startup_var","backup_status","display_var","health","edit_state"):
            setattr(self,name,None)
        self.window.destroy()

    def _editor_closed(self,editor):
        if self.theme_editor is editor:
            self.theme_editor=None

    def _editor_saved(self,draft):
        frozen=draft.freeze()
        root=self.root
        with self.archive_scope() as entered:
            if not entered:
                raise RuntimeError("Otra operación está activa.")
            ident=self.run_archive_job(lambda p:frozen.commit(root,p),
                heading="Guardando seis imágenes",
                note="La colección se publicará completa o no se publicará. No cambia el fondo activo.")
            try:
                self.backup_after_change()
                if not self._exit_pending:
                    self.refresh_gallery(ident)
                    self.show_preview()
                    self.show_page("home")
                    self.status.set("Colección guardada. Pulsa Guardar cambios para activarla.")
            except ERRORS as exc:
                self.status.set("Colección guardada; vuelve a abrir la galería: "+str(exc))

    def _read_editor_batch(self,assignment):
        with self.archive_scope() as entered:
            if not entered:
                raise RuntimeError("Otra operación está activa.")
            items=self.run_archive_job(lambda progress:ThemeDraft.read_batch(assignment,progress),heading="Validando imágenes del borrador",note="No se modifican colecciones guardadas.",cancellable=True)
        return None if self._exit_pending or self.closing else items

    def _open_editor(self,draft_factory,*,worker=False):
        if getattr(self,"_archive_active",False):
            return
        if self.theme_editor is not None and not self.theme_editor.closed:
            self.theme_editor.window.lift()
            return
        try:
            if worker:
                with self.archive_scope() as entered:
                    if not entered:
                        return
                    draft=self.run_archive_job(draft_factory,heading="Preparando seis fases del borrador",
                        note="No se modifican colecciones guardadas.",cancellable=True)
                if self._exit_pending or self.closing:
                    return
            else:
                draft=draft_factory()
            self.theme_editor=ThemeEditor(self.window,draft,self._editor_saved,self._editor_closed,read_batch=self._read_editor_batch)
        except PreviewCancelled:
            self.status.set("Preparación cancelada; no se guardaron cambios.")
        except ERRORS as exc:
            messagebox.showerror("ShiftMe",str(exc),parent=self.window)

    def import_custom(self):
        self._open_editor(ThemeDraft)

    def duplicate_theme(self):
        root,ident=self.root,self.selected_theme()
        self._open_editor(lambda p:ThemeDraft.duplicate(root,ident,p),worker=True)

    def recover_theme(self):
        if self._apply_job.busy or self._archive_active or self._exit_pending:
            self.status.set("Termina la operación actual antes de reparar una colección.")
            return
        if self.theme_editor is not None:
            self.theme_editor.window.lift()
            return
        if not self.damaged:
            return
        copy=None
        with self.archive_scope() as entered:
            if not entered:
                return
            choice=RecoveryPicker(self.window,self.damaged).result
            if not choice or self._archive_quit:
                return
            root=self.root
            try:
                plan=self.run_archive_job(lambda p:inspect_repair(root,choice,progress=p),
                    heading="Comprobando originales",cancellable=True)
            except PreviewCancelled:
                return
            except ERRORS:
                copy=choice
            else:
                if not plan.damaged:
                    self.refresh_gallery()
                    return
                if self._archive_quit:
                    return
                action=messagebox.askyesnocancel("Recuperar colección",f"Se pueden reparar {len(plan.damaged)} BMP sin cambiar los originales ni el ID. Se conservarán los bytes dañados. Si es la colección activa, se pausará la automatización.\n\nSí: reparar. No: crear una copia nueva. Cancelar: no cambiar nada.",parent=self.window)
                if action is None or self._archive_quit:
                    return
                if not action:
                    copy=choice
                else:
                    try:
                        if self.settings.theme==choice:
                            self._pause_session()
                        expected=self._saved_settings
                        count,state=self.run_archive_job(lambda p:repair_derived(root,plan,expected,progress=p),
                            heading="Reparando imágenes derivadas",note="Se conservan los originales y las pruebas del daño.")
                        self._saved_settings=state
                        if self.settings.theme==choice:
                            self.settings=replace(self.settings,automatic=False)
                            self.enabled.set(False)
                        self._invalidate_wallpaper()
                        if not self._archive_quit:
                            self.refresh_gallery(choice)
                            self.show_preview(force=True)
                            self.update_live()
                        self.backup_after_change()
                        self.status.set(f"{count} BMP reparados. Originales y colección conservados.")
                    except ERRORS as exc:
                        self._pause_uncertain_import()
                        if not self._archive_quit:
                            messagebox.showerror("ShiftMe",str(exc),parent=self.window)
        if copy is not None and not self._exit_pending:
            self._open_editor(lambda p:ThemeDraft.recover(self.root,copy,p),worker=True)

    def reset_theme(self):
        if getattr(self,"_archive_active",False):
            return
        self.theme_var.set(next(k for k,v in self.choices.items() if v=="horizon"))
        self._last_gallery_id="horizon"
        self.show_preview()

    def export(self):
        self._export_archive(False)

    def export_all(self):
        self._export_archive(True)

    def share_collection(self):
        """Share the selected preview collection, not the active profile."""
        with self.archive_scope() as entered:
            if not entered:
                return
            try:
                root,ident,expected=self.root,self.selected_theme(),self._saved_settings
                if ident=="horizon":
                    raise ValueError("Elige una colección personalizada de seis imágenes.")
                dest=filedialog.asksaveasfilename(parent=self.window,title="Compartir colección sin tus ajustes",
                    defaultextension=".shiftme",filetypes=[("Colección ShiftMe","*.shiftme")])
                if not dest or self._archive_quit:
                    return
                self.run_archive_job(lambda p:export_collection(root,ident,expected,dest,progress=p),
                    heading="Preparando paquete independiente",
                    note="Se compartirán los seis originales con horarios predeterminados y automatización desactivada.")
                self.status.set("Colección compartida y verificada. Tus preferencias no se incluyeron.")
            except ERRORS as exc:
                if not self._archive_quit:
                    messagebox.showerror("No se pudo compartir la colección",str(exc),parent=self.window)

    def share_lot(self):
        """Export only explicitly selected six-phase collections."""
        with self.archive_scope() as entered:
            if not entered:
                return
            try:
                root,expected=self.root,self._saved_settings
                snapshot=self.run_archive_job(lambda p:gallery_snapshot(root,p),
                    heading="Verificando colecciones",cancellable=True)
                if self._archive_quit:
                    return
                if not shareable_themes(snapshot.themes):
                    raise ValueError("No hay colecciones personalizadas completas para compartir.")
                selected=ask_share(self.window,snapshot.themes,self.selected_theme(),
                                   cancelled=lambda:self._archive_quit)
                if not selected or self._archive_quit:
                    return
                dest=filedialog.asksaveasfilename(parent=self.window,title="Compartir lote sin tus ajustes",
                    defaultextension=".zip",filetypes=[("Lote de colecciones ShiftMe","*.zip")])
                if not dest or self._archive_quit:
                    return
                result=self.run_archive_job(lambda p:export_collection_lot(root,selected,expected,dest,progress=p),
                    heading="Preparando lote ZIP",note="Se verifican los originales y los paquetes antes de publicar el ZIP.")
                self.status.set(f"{result.count} colecciones compartidas · {result.bytes/1048576:.1f} MiB. Sin tus preferencias.")
            except PreviewCancelled:
                self.status.set("Selección cancelada. No se creó un lote.")
            except ERRORS as exc:
                if not self._archive_quit:
                    messagebox.showerror("No se pudo compartir el lote",str(exc),parent=self.window)

    def _export_archive(self,full):
        with self.archive_scope() as entered:
            if not entered:
                return
            dest=filedialog.asksaveasfilename(
                defaultextension=".shiftmelibrary" if full else ".shiftme",
                filetypes=[("Biblioteca ShiftMe","*.shiftmelibrary")] if full else [("ShiftMe","*.shiftme")])
            if not dest or self._archive_quit:
                return
            try:
                root,settings=self.root,self._saved_settings
                writer=export_library if full else export_selected
                self.run_archive_job(lambda progress:writer(root,settings,dest,progress=progress),
                                     heading="Exportando biblioteca" if full else "Exportando colección",
                                     note="Se verificará el archivo antes de publicarlo. No se reemplazarán archivos existentes.")
                self.status.set("Biblioteca completa exportada y verificada." if full else "Respaldo de tema activo y horarios verificado.")
            except ERRORS as exc:
                messagebox.showerror("ShiftMe",str(exc),parent=self.window)

    def _pause_uncertain_import(self):
        self._pause_session()
        self.status.set("Importación no confirmada. Automatización pausada en esta sesión; revisa los datos o reabre ShiftMe.")

    def verify_portable_backup(self):
        with self.archive_scope() as entered:
            if not entered:
                return
            path=filedialog.askopenfilename(parent=self.window,title="Verificar respaldo o lote sin importar",
                filetypes=[("Respaldos y lotes ShiftMe","*.shiftme *.shiftmelibrary *.zip"),("Lotes ZIP","*.zip")])
            if not path or self._archive_quit:
                return
            try:
                result=self.run_archive_job(lambda progress:verify_backup(self.root,path,progress=progress),
                    heading="Verificando archivo independiente",note="Solo lectura. No se importarán datos.",cancellable=True)
                if self._archive_quit:
                    return
                messagebox.showinfo("Archivo verificado",backup_verification_summary(result),parent=self.window)
            except PreviewCancelled:
                self.status.set("Verificación cancelada; no se importaron datos.")
            except ERRORS as exc:
                if not self._archive_quit:
                    messagebox.showerror("No se pudo verificar el archivo",str(exc),parent=self.window)

    def add_portable_collection(self):
        """One preview and one confirmed batch; keep active settings untouched."""
        with self.archive_scope() as entered:
            if not entered:
                return
            paths=filedialog.askopenfilenames(parent=self.window,title="Agregar colecciones extra",
                                             filetypes=[("Colecciones y lotes ShiftMe","*.shiftme *.zip"),("Colecciones ShiftMe","*.shiftme"),("Lotes ZIP","*.zip")])
            if not paths or self._archive_quit:
                return
            inspector=lambda p:inspect_selection(paths,progress=p)
            note="Solo lectura. No se cambiarán tus preferencias."
            selected=self.selected_theme()
            try:
                selection=self.run_archive_job(inspector,
                    heading="Comprobando las colecciones",note=note,cancellable=True)
                if self._archive_quit:
                    return
                chosen=ask_collections(self.window,selection.previews,
                    cancelled=lambda:self._archive_quit,sources=selection.labels)
                if self._archive_quit or not chosen:
                    return
                root,expected=self.root,self._saved_settings
                results=self.run_archive_job(
                    lambda p:add_selection(root,selection,expected,indices=chosen,progress=p),
                    heading="Agregando colecciones",note="Se conservan el fondo activo y la programación.")
                count=sum(r.added for r in results)
                if count:
                    self.backup_after_change()
                if not self._archive_quit:
                    self.refresh_gallery(selected)
                    self.status.set(f"Agregadas: {count} · Ya existentes: {len(results)-count}. Fondo y horarios sin cambios.")
            except PreviewCancelled:
                self.status.set("Vista previa cancelada. No se agregaron colecciones.")
            except PartialCollectionImport as exc:
                self.backup_after_change()
                if not self._archive_quit:
                    self.refresh_gallery(selected)
                    messagebox.showerror("Importación parcial",str(exc),parent=self.window)
            except ERRORS as exc:
                if not self._archive_quit:
                    messagebox.showerror("No se pudieron agregar las colecciones",str(exc),parent=self.window)

    def import_backup(self):
        self._import_archive(False)

    def import_all(self):
        self._import_archive(True)

    def _import_archive(self,full):
        with self.archive_scope() as entered:
            if not entered:
                return
            path=filedialog.askopenfilename(
                filetypes=[("Biblioteca ShiftMe","*.shiftmelibrary")] if full else [("ShiftMe","*.shiftme")])
            if not path or self._archive_quit:
                return
            attempted=False
            try:
                if full:
                    settings,names,receipt=self.run_archive_job(
                        lambda progress:inspect_library(path,with_receipt=True,progress=progress),cancellable=True)
                    label=f"Agregar {len(names)} colecciones sin reemplazar las actuales."
                else:
                    settings,name,receipt=self.run_archive_job(
                        lambda progress:inspect_selected(path,progress=progress),cancellable=True)
                    label=f"Colección: {name}. No se reemplazarán originales."
                if self._archive_quit:
                    return
                summary=f"{label}\nHorarios: {', '.join(settings.schedule.times)}\nPantalla: {DISPLAY_LABELS[settings.display_mode]}\n\nLa automatización quedará desactivada. ¿Continuar?"
                if not messagebox.askyesno("ShiftMe",summary,parent=self.window) or self._archive_quit:
                    return
                attempted=True
                self._pause_session()
                root,expected=self.root,self._saved_settings
                if full:
                    restored,count=self.run_archive_job(
                        lambda progress:import_library(root,path,expected,expected_digest=receipt,progress=progress),
                        heading="Importando biblioteca",note="La restauración confirmada no puede interrumpirse durante la escritura.")
                else:
                    restored=self.run_archive_job(
                        lambda progress:import_selected(root,path,expected,expected_digest=receipt,progress=progress),
                        heading="Importando colección",note="La restauración confirmada no puede interrumpirse durante la escritura.")
                    count=1
                self.settings=self._saved_settings=restored
                self._invalidate_wallpaper()
                for var,value in zip(self.timevars,self.settings.schedule.times):
                    var.set(value)
                self.enabled.set(False)
                self.display_var.set(DISPLAY_LABELS[self.settings.display_mode])
                self.refresh_gallery()
                self.show_preview()
                self.update_live()
                self.backup_after_change()
                self.status.set(f"{count} colecciones agregadas. Automatización desactivada." if full else "Respaldo importado. Automatización desactivada.")
            except PreviewCancelled:
                self.status.set("Vista previa cancelada. No se importaron colecciones.")
            except ERRORS as exc:
                if attempted:
                    self._pause_uncertain_import()
                messagebox.showerror("ShiftMe",str(exc),parent=self.window)

    def update_live(self,now=None):
        now=now or datetime.now()
        current=self.settings.schedule.phase(now)
        next_phase,start,remaining=self.settings.schedule.next_transition(now)
        hours,mins=divmod(remaining,60)
        countdown=(f"{hours}h " if hours else "")+f"{mins}m"
        self.update_edit_state()
        text="Ahora: "+LABELS[current]+" · Próximo: "+LABELS[next_phase]+" "+start+" ("+countdown+") · "+("Automático" if self.settings.automatic else "Pausado")
        if self.live.get()!=text:
            self.live.set(text)
        if self.follow_current and self.preview_phase.get()!=LABELS[current]:
            self.preview_phase.set(LABELS[current])
            self.show_preview()

    def _plan_timer(self,now):
        if self.closing or self._exit_pending or self._apply_job.busy or self._archive_active or self._manual_pending:
            return
        plan=self.scheduler.plan(self.settings,now)
        if isinstance(plan,TickPlan):
            self._submit_wallpaper(plan.settings,plan.phase,"timer",plan)
        elif plan.state=="retry":
            self.journal.record("timer-retry",self.settings)
            self.status.set(f"Cambio pendiente; reintento en {plan.retry_seconds} s: {plan.error}")

    def tick(self):
        if self.closing or self._exit_pending:
            return
        self._timer_after=None
        try:
            now=datetime.now()
            self.update_live(now)
            if self._apply_job.busy:
                epoch,request,kind,_=self._apply_context
                if kind=="timer" and epoch==self._wallpaper_epoch and (
                        not self.settings.automatic or self.settings.schedule.phase(now)!=request.phase):
                    self._invalidate_wallpaper()
                return
            if self._archive_active or self._manual_pending or self._native_batch.pending:
                return
            if self.settings.display_mode!="system":
                self._start_geometry()
            else:
                self._plan_timer(now)
        except ERRORS as exc:
            self.journal.record("timer-error",self.settings)
            self.status.set("Cambio pendiente: "+str(exc))
        finally:
            if not self.closing and not self._exit_pending:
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
            self.about_dialog=About(self.window,on_close=self._about_closed)
        except ERRORS as exc:
            messagebox.showerror("Acerca de — no disponible",str(exc))

def startup_profile(root,progress=None):
    """Verify before the scheduler exists; never silently reset lost settings."""
    root=Path(root)
    notify(progress,"Comprobando preferencias",0,1)
    settings=load_settings(root)
    if not (root/"settings.json").exists():
        # A library-only profile legitimately has default settings. Historical
        # nondefault or unreadable generations instead require explicit recovery.
        valid,damaged=inventory(root,progress=progress,decode=True)
        live_count=len(_all_ids(root))
        if damaged or any(item.settings!=Settings() or item.count>live_count for item in valid):
            raise ValueError("Faltan los ajustes principales; existen respaldos históricos. Recuperación requerida.")
    notify(progress,"Comprobando colección activa",0,1)
    check=(lambda:notify(progress,"Comprobando colección activa",0,1)) if progress is not None else None
    validate_theme(root,settings,check=check)
    notify(progress,"Perfil verificado",1,1)
    return settings


def startup_job(window,operation,heading,*,cancellable=True):
    if isinstance(window,StartupSplash):
        return window.run(operation,heading,cancellable=cancellable)
    if window is None:
        return operation(None)
    job=PreviewJob(operation,cancellable=cancellable)
    window.protocol("WM_DELETE_WINDOW",job.cancel)
    try:
        return wait_preview(window,job,title="ShiftMe — inicio y recuperación",
                            heading=heading,note=("Todavía no se han modificado tus datos." if cancellable else
                            "Operación confirmada. Se verificará antes de continuar."))
    finally:
        # The temporary startup surface must not destroy the root between jobs.
        window.protocol("WM_DELETE_WINDOW",lambda:None)


def startup_backup(window,root):
    root=Path(root)
    if not (root/"settings.json").exists() and not (root/"themes").exists():
        return "Respaldo automático: aún no hay datos personalizados."
    try:
        count,damaged=startup_job(window,lambda p:create_generation(root,progress=p),
                                  "Verificando respaldo automático",cancellable=False)
        return f"Respaldo automático: {count}/2 generaciones verificadas; {damaged} dañadas conservadas."
    except ERRORS as exc:
        return "Datos guardados; respaldo pendiente: "+str(exc)


def recover_ui(window,root):
    # Prefer preserving current settings and ID when only a derived image failed.
    def inspect_current(progress):
        notify(progress,"Comprobando originales de la colección activa",0,1)
        try:
            state=receipt(root)
            current=load_settings(root)
            plan=inspect_repair(root,current.theme) if current.theme!="horizon" else None
            if receipt(root)!=state:
                raise ValueError("Los ajustes cambiaron durante la revisión")
            return current,plan,state
        except ERRORS:
            return None,None,None
    try:
        current,plan,state=startup_job(window,inspect_current,"Buscando reparación exacta")
        if plan is not None and plan.damaged:
            if messagebox.askyesno("Reparación de ShiftMe",f"Reparar {len(plan.damaged)} imágenes derivadas, conservar originales y horarios actuales, y pausar la automatización?",parent=window):
                startup_job(window,lambda p:repair_derived(root,plan,current,expected_receipt=state,progress=p),
                            "Reparando imágenes derivadas",cancellable=False)
                return True
        options=startup_job(window,lambda p:candidates(root,progress=p),"Buscando ajustes recuperables")
        for slot,settings,state in options:
            if messagebox.askyesno("Recuperación de ShiftMe",f"Respaldo {slot}\\nHorarios: {', '.join(settings.schedule.times)}\\nTema: {settings.theme}\\nRestaurar con automatización desactivada?",parent=window):
                startup_job(window,lambda p:restore(root,slot,state,progress=p),
                            "Restaurando ajustes",cancellable=False)
                return True
        options=startup_job(window,lambda p:recovery_options(root,progress=p),"Verificando generaciones históricas")
        for item,state in options:
            if messagebox.askyesno("Recuperación de biblioteca",f"Generación: {item.path.name}\\n{item.count} colecciones. Restaurar sin reemplazar las actuales y con cambios automáticos desactivados? Si falta capacidad, solo se reutilizarán colecciones idénticas verificadas.",parent=window):
                startup_job(window,lambda p:restore_generation(root,item,state,progress=p),
                            "Restaurando biblioteca",cancellable=False)
                return True
    except PreviewCancelled:
        return False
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
    splash=None
    enable_dpi_awareness()
    try:
        root=data_root()
        with ExitStack() as stack:
            try:
                stack.enter_context(exclusive(root/"app.lock"))
            except BusyError:
                if notify_existing(root,show=not args.background):
                    return 0
                if args.background:
                    # A scheduled background launch never opens a competing
                    # window while the update or another startup owns the profile.
                    return 1
                raise RuntimeError("ShiftMe está ocupado iniciando o actualizándose. Vuelve a abrirlo al terminar.")
            # A rejected duplicate must not create the Setup presence mutex.
            try:
                stack.enter_context(installer_presence())
            except SetupBusyError:
                if args.background:
                    return 1
                raise
            activation=stack.enter_context(activation_receiver(root))
            window=tk.Tk()
            window.title("ShiftMe — preparación")
            startup_icon=tk_product_icon(window,48)
            window.iconphoto(True,startup_icon)
            window.geometry("480x160")
            window.withdraw()
            splash=None if args.background else StartupSplash(window)
            surface=splash or window
            try:
                verified=startup_job(surface,lambda p:startup_profile(root,p),"Comprobando perfil")
            except PreviewCancelled:
                if splash is not None: splash.close()
                window.destroy()
                return 1
            except ERRORS:
                if splash is not None:
                    splash.close()
                    splash=None
                    surface=window
                # An unattended login may not consent to a destructive recovery.
                # Show the explicit recovery UI, with no scheduler running.
                window.deiconify()
                if not recover_ui(window,root):
                    raise ValueError("Recuperación cancelada o no disponible. Originales conservados.")
                verified=startup_job(window,lambda p:startup_profile(root,p),"Verificando perfil recuperado")
                if verified.automatic:
                    raise ValueError("La recuperación no confirmó la pausa de automatización.")
            # Keep existing synchronous backup behavior for unattended login
            # and explicit recovery. Foreground startup starts the same
            # coalescing backup lane only after the fully painted dashboard.
            backup_state=None if splash is not None else startup_backup(surface,root)
            initial_gallery=startup_job(surface,lambda p:gallery_snapshot(root,p),"Verificando biblioteca")
            if splash is not None:
                splash.stage.set("Preparando interfaz…")
                splash.window.update_idletasks()
            startup=None
            try:
                startup=installed_startup()
            except ERRORS:
                pass
            app=App(window,root,tray=NativeTray(),startup=startup,background=args.background,
                    activation=activation,initial_backup=backup_state,verified_settings=verified,
                    initial_gallery=initial_gallery,startup_preparing=splash is not None)
            if splash is not None:
                request=app.prepare_startup_surface()
                splash.window.lift()
                def prepare_first(progress):
                    gate=MutationGate()
                    progress("Preparando vista del escritorio",0,1)
                    result=render_preview(root,request,gate)
                    progress("Vista preparada",1,1)
                    return result
                try:
                    first=splash.run(prepare_first,"Preparando vista del escritorio")
                except PreviewCancelled:
                    splash.close()
                    app.quit()
                    return 1
                except ERRORS as exc:
                    first=exc
                app.reveal_startup_surface(request,first)
                splash.close()
                app.start_runtime()
            elif not args.background:
                window.deiconify()
            window.mainloop()
            prepared=app.prepared_update
        if prepared is not None:
            try:
                # Do not keep the old installed process alive: Windows may
                # otherwise lock the executable and DLLs that Setup replaces.
                handoff_update(root,prepared)
            except Exception as exc:
                window=None
                raise RuntimeError("No se abrió el instalador. El respaldo se conserva. "+str(exc)) from exc
    except ERRORS as exc:
        try:
            if splash is not None:
                splash.close()
            if window is None:
                window=tk.Tk()
            window.withdraw()
            if os.name=="nt":
                cloak_dashboard(window,False)
            else:
                window.attributes("-alpha",1.0)
            messagebox.showerror("ShiftMe — inicio","No se iniciaron cambios automáticos.\n"+str(exc),parent=window)
            window.destroy()
        except tk.TclError:
            pass
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
