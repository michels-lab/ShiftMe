"""Bounded JSON line interface to the existing engine; migration validation.

Mutation operations require an owned native runtime session. Production
uses only the canonical per-user profile; arbitrary paths remain read-only
except for the existing isolated hosted fixture.
Generated thumbnails may be written by the existing verified preview cache.
The profile path is supplied by the native process, never by the web page.
"""
import argparse
import base64
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
from queue import Queue, Empty
from threading import Thread
import sys
import os
import tempfile
from PIL import Image
from . import __version__
from .core import PHASES,PHASE_LABELS,DEFAULT_TIMES,Settings,Schedule
from .library import gallery_snapshot
from .profile_bootstrap import startup_profile
from .wallpaper_engine import PreviewRequest,MutationGate,render_preview,OperationCancelled
from .desktop_session import ProfileSession
from .runtime_session import RuntimeProfileSession
from .locking import exclusive

MAX_REQUEST=4096
MAX_RESPONSE=4*1024*1024

class Bridge:
    def __init__(self,root,*,session_factory=None,startup=None,updates=None):
        self.root=Path(root)
        self.settings=None
        self.themes={}
        self.session_factory=session_factory
        self.session=None
        self.startup=startup
        self.editor=None
        self.portability=None
        self.updates=updates

    def dispatch(self,request):
        if type(request) is not dict or type(request.get("id")) is not int or not 0<=request["id"]<2**31:
            raise ValueError("Invalid request")
        op=request.get("op")
        if op=="state":
            if set(request)!={"id","op"}:
                raise ValueError("Unexpected state arguments")
            if isinstance(self.session,RuntimeProfileSession):
                self.settings=self.session.settings
            else:
                self.settings=startup_profile(self.root)
                self.session=(self.session_factory(self.root,self.settings)
                              if self.session_factory is not None else None)
            gallery=gallery_snapshot(self.root)
            self.themes={"horizon":{"id":"horizon","name":"Horizonte","phase_count":6}}
            self.themes.update({x.id:{"id":x.id,"name":x.name,"phase_count":x.phase_count} for x in gallery.themes})
            now=datetime.now()
            phase=self.settings.schedule.phase(now)
            next_phase,start,minutes=self.settings.schedule.next_transition(now)
            from .native_portability import included_catalog
            return {"included":included_catalog(),"version":__version__,"settings":self.settings.encode(),
                    "phase":phase,"next_phase":next_phase,"next_time":start,
                    "next_minutes":minutes,"phases":list(PHASES),"labels":PHASE_LABELS,
                    "schedule_presets":{"default":list(Schedule(DEFAULT_TIMES).times),
                                        "uniform":list(Schedule(("00:00","04:00","08:00","12:00","16:00","20:00")).times)},
                    "themes":list(self.themes.values()),"damaged_count":len(gallery.damaged),
                    "editable":self.session is not None and not self.settings.automatic,
                    "runtime":isinstance(self.session,RuntimeProfileSession),
                    "startup":self.startup_state(),
                    "library_editor":isinstance(self.session,RuntimeProfileSession),
                    "updates":self.updates.initialize() if self.updates is not None else None}
        if op=="preview":
            if set(request)!={"id","op","theme","phase","mode","width","height"} or self.settings is None:
                raise ValueError("Verify profile before preview")
            theme,phase,mode=request["theme"],request["phase"],request["mode"]
            width,height=request["width"],request["height"]
            if not all(isinstance(v,str) for v in (theme,phase,mode)) or theme not in self.themes or phase not in PHASES:
                raise ValueError("Invalid preview selection")
            Settings(theme=theme,display_mode=mode)
            if self.themes[theme]["phase_count"]!=6:
                raise ValueError("Colección histórica: requiere completar las seis fases.")
            if type(width) is not int or type(height) is not int or not (64<=width<=960 and 64<=height<=540):
                raise ValueError("Invalid preview dimensions")
            # Existing native monitor backend remains authoritative.
            probe=None
            if mode in ("fit_all","fill_all"):
                from .monitor_wallpaper import MonitorAdapter,native_desktop
                probe=MonitorAdapter(self.root,native_desktop).monitors
            raw=render_preview(self.root,PreviewRequest(theme,phase,mode,None,height,probe,width),MutationGate())
            with Image.open(BytesIO(raw),formats=["PPM"]) as image:
                if image.width>width or image.height>height:
                    raise ValueError("Preview exceeded requested dimensions")
                output=BytesIO()
                image.save(output,format="PNG")
            return {"theme":theme,"phase":phase,"mode":mode,"png":base64.b64encode(output.getvalue()).decode("ascii")}
        if op in ("draft_begin","draft_pick","draft_clear","draft_swap","draft_batch","draft_undo","draft_cancel","draft_commit"):
            if not isinstance(self.session,RuntimeProfileSession):
                raise ValueError("Native editor unavailable")
            from .native_draft import NativeDraft
            if self.editor is None:self.editor=NativeDraft(self.session)
            fields={"draft_begin":{"source"},"draft_pick":{"phase","path"},
                    "draft_clear":{"phase"},"draft_swap":{"first","second"},
                    "draft_batch":{"assignment"},"draft_undo":set(),"draft_cancel":set(),"draft_commit":{"name"}}[op]
            if set(request)!={"id","op"}|fields:raise ValueError("Invalid draft operation")
            if op=="draft_begin":
                source=request["source"]
                if source is not None and source not in self.themes:raise ValueError("Unknown collection")
                return self.editor.begin(source)
            if op=="draft_pick":return self.editor.pick(request["phase"],request["path"])
            if op=="draft_batch":return self.editor.batch(request["assignment"])
            if op=="draft_undo":return self.editor.undo()
            if op=="draft_clear":return self.editor.clear(request["phase"])
            if op=="draft_swap":return self.editor.swap(request["first"],request["second"])
            if op=="draft_cancel":return self.editor.cancel()
            result=self.editor.commit(request["name"])
            # New collections remain inactive; return a refreshed gallery only.
            gallery=gallery_snapshot(self.root)
            self.themes={"horizon":{"id":"horizon","name":"Horizonte","phase_count":6}}
            self.themes.update({x.id:{"id":x.id,"name":x.name,"phase_count":x.phase_count} for x in gallery.themes})
            return {**result,"themes":list(self.themes.values()),"damaged_count":len(gallery.damaged)}
        if op in ("collection_review","collection_commit","collection_cancel","collection_export","backup_export","backup_verify","backup_review","backup_restore","included_review"):
            if not isinstance(self.session,RuntimeProfileSession):
                raise ValueError("Native portability unavailable")
            from .native_portability import NativePortability
            if self.portability is None:self.portability=NativePortability(self.session)
            fields={"collection_review":{"path"},"collection_commit":{"indices"},
                    "collection_cancel":set(),"collection_export":{"theme","path"},
                    "backup_export":{"path"},"backup_verify":{"path"},
                    "backup_review":{"path"},"backup_restore":set(),"included_review":{"file"}}[op]
            if set(request)!={"id","op"}|fields:raise ValueError("Invalid portability operation")
            if op=="collection_review":return self.portability.inspect(request["path"])
            if op=="included_review":return self.portability.included(request["file"])
            if op=="collection_cancel":return self.portability.cancel()
            if op=="collection_export":return self.portability.export(request["theme"],request["path"])
            if op=="backup_export":return self.portability.backup_export(request["path"])
            if op=="backup_verify":return self.portability.backup_verify(request["path"])
            if op=="backup_review":return self.portability.backup_review(request["path"])
            if op=="backup_restore":
                result=self.portability.backup_restore()
                self.settings=self.session.settings
            else:
                result=self.portability.commit(request["indices"])
            gallery=gallery_snapshot(self.root)
            self.themes={"horizon":{"id":"horizon","name":"Horizonte","phase_count":6}}
            self.themes.update({x.id:{"id":x.id,"name":x.name,"phase_count":x.phase_count} for x in gallery.themes})
            return {**result,"themes":list(self.themes.values()),"damaged_count":len(gallery.damaged)}
        if op in ("update_start","update_status","update_consent"):
            if self.updates is None or not isinstance(self.session,RuntimeProfileSession):
                raise ValueError("Update discovery unavailable")
            if op=="update_consent":
                if set(request)!={"id","op","enabled"} or type(request["enabled"]) is not bool:
                    raise ValueError("Explicit consent required")
                return self.updates.consent(request["enabled"])
            if set(request)!={"id","op"}:raise ValueError("Unexpected update arguments")
            return self.updates.start() if op=="update_start" else self.updates.status()
        if op=="startup_set":
            if (set(request)!={"id","op","enabled"} or type(request["enabled"]) is not bool or
                    self.startup is None or not isinstance(self.session,RuntimeProfileSession)):
                raise ValueError("Startup registration unavailable")
            self.startup.set_enabled(request["enabled"])
            return {"startup":self.startup.state()}
        if op=="native_reconcile":
            if set(request)!={"id","op","events"} or not isinstance(self.session,RuntimeProfileSession):
                raise ValueError("Native runtime operation unavailable")
            return self.session.native_reconcile(request["events"])
        if op in ("status","pause","resume"):
            if set(request)!={"id","op"} or not isinstance(self.session,RuntimeProfileSession):
                raise ValueError("Runtime operation unavailable")
            result=getattr(self.session,op)()
            self.settings=self.session.settings
            return result
        if op in ("save","audition"):
            if self.session is None:
                raise ValueError("Read-only session")
            expected={"id","op","theme","mode",("times" if op=="save" else "phase")}
            if set(request)!=expected or request["theme"] not in self.themes or self.themes[request["theme"]]["phase_count"]!=6:
                raise ValueError("Invalid collection or action")
            if op=="save":
                result=self.session.save(request["theme"],request["mode"],request["times"])
                self.settings=self.session.settings
                return result
            return self.session.audition(request["theme"],request["mode"],request["phase"])
        raise ValueError("Unsupported operation")

    def startup_state(self):
        if self.startup is None:return "unavailable"
        try:return self.startup.state()
        except (OSError,ValueError,RuntimeError):return "unavailable"

def _reply(bridge,line,sink):
    if len(line)>MAX_REQUEST or not line.endswith(b"\n"):
        raise ValueError("Request framing limit")
    ident=None
    try:
        request=json.loads(line)
        if type(request) is dict and type(request.get("id")) is int:
            ident=request["id"]
        result={"id":ident,"ok":True,"data":bridge.dispatch(request)}
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,OperationCancelled):
        result={"id":ident,"ok":False,"error":"No se pudo confirmar la solicitud. Revisa el estado antes de repetirla."}
    data=json.dumps(result,ensure_ascii=True,separators=(",",":")).encode("ascii")+b"\n"
    if len(data)>MAX_RESPONSE:raise ValueError("Response framing limit")
    sink.write(data);sink.flush()

def serve(root,source,sink,*,session_factory=None,runtime=False,interval=.2,startup=None,updates=None):
    bridge=Bridge(root,session_factory=session_factory,startup=startup,updates=updates)
    if not runtime:
        while True:
            line=source.readline(MAX_REQUEST+1)
            if not line:return
            _reply(bridge,line,sink)
    # The reader owns only the bounded byte stream, never the profile. The
    # owner thread can tick during silence, including when the host is hidden.
    inbox=Queue(maxsize=1)
    def read():
        try:
            while True:
                line=source.readline(MAX_REQUEST+1)
                inbox.put(line)
                if not line or len(line)>MAX_REQUEST or not line.endswith(b"\n"):return
        except (OSError,ValueError) as exc:
            inbox.put(exc)
    Thread(target=read,name="ShiftMeBridgeReader",daemon=True).start()
    try:
        while True:
            try:line=inbox.get(timeout=interval)
            except Empty:line=None
            if line==b"":return
            if isinstance(line,Exception):raise line
            if line is not None:_reply(bridge,line,sink)
            if isinstance(bridge.session,RuntimeProfileSession):
                bridge.session.tick()
    finally:
        if isinstance(bridge.session,RuntimeProfileSession):
            bridge.session.close()

def native_session(root,settings):
    from .windows import apply_wallpaper,primary_display_size,get_wallpaper
    from .display import DisplayAdapter
    from .monitor_wallpaper import MonitorAdapter,native_desktop
    return RuntimeProfileSession(root,settings,
                                 DisplayAdapter(root,apply_wallpaper,primary_display_size,readback=get_wallpaper),
                                 MonitorAdapter(root,native_desktop))

def production_hello(sink,state,**fields):
    sink.write(json.dumps({"admission":state,**fields},ensure_ascii=True).encode("ascii")+b"\n")
    sink.flush()

def native_startup():
    """Only a bundled engine with its normal adjacent host owns Run registration."""
    if os.name!="nt" or not getattr(sys,"frozen",False):
        return None
    exe=Path(sys.executable).resolve(strict=True)
    if exe.name.casefold()!="shiftmeengine.exe" or exe.parent.name.casefold()!="engine":
        return None
    host=exe.parent.parent/"ShiftMe.exe"
    if not host.is_file():return None
    from .startup import Startup,command_for,registry_backend
    return Startup(command_for(host),*registry_backend())

def admit_profile(root,source,sink):
    """A damaged profile can only continue after a reviewed explicit choice."""
    try:
        startup_profile(root)
        return True
    except (OSError,ValueError,RuntimeError,KeyError,TypeError):
        pass
    from .native_recovery import NativeRecovery
    production_hello(sink,"reviewing")
    review=NativeRecovery(root)
    choices=review.inspect()
    if not choices:
        raise ValueError("No verified recovery choice")
    production_hello(sink,"recovery",choices=choices)
    line=source.readline(MAX_REQUEST+1)
    if not line:
        return False
    if len(line)>MAX_REQUEST or not line.endswith(b"\n"):
        raise ValueError("Invalid recovery framing")
    request=json.loads(line)
    if request=={"op":"cancel"}:
        production_hello(sink,"cancelled")
        return False
    if type(request) is not dict or set(request)!={"op","id"} or request["op"]!="recover":
        raise ValueError("Invalid recovery confirmation")
    review.confirm(request["id"])
    return True

def serve_production(source,sink,*,background=False):
    """Hold the existing profile lease and Setup guard for the engine lifetime.

    Only a local native owner chooses this mode; web requests cannot supply
    a path or change admission. The existing activation event also works
    across the old and new desktop frontends.
    """
    from contextlib import ExitStack
    from .core import data_root
    from .locking import BusyError
    from .activation import activation_receiver,notify_existing,event_name
    from .install_lifecycle import installer_presence
    try:
        root=data_root()
        with ExitStack() as stack:
            try:
                stack.enter_context(exclusive(root/"app.lock"))
            except BusyError:
                if notify_existing(root,show=not background):
                    production_hello(sink,"existing")
                    return 0
                raise
            stack.enter_context(installer_presence())
            stack.enter_context(activation_receiver(root))
            # Validate or explicitly recover before creating any scheduler.
            if not admit_profile(root,source,sink):
                return 0
            production_hello(sink,"owner",activation=event_name(root))
            from .native_update_discovery import NativeUpdateDiscovery
            serve(root,source,sink,session_factory=native_session,runtime=True,startup=native_startup(),updates=NativeUpdateDiscovery(root))
            return 0
    except (OSError,ValueError,RuntimeError,TypeError,KeyError):
        # The pre-admission error is intentionally generic and path-free.
        # If an admitted pipe has failed, a second hello is harmless: the
        # native host rejects unexpected RPC framing and shuts down.
        try:
            production_hello(sink,"error")
        except OSError:
            pass
        return 1

def main(argv=None):
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--profile",type=Path)
    mode.add_argument("--production",action="store_true")
    mode.add_argument("--remove-owned-startup",action="store_true")
    parser.add_argument("--background",action="store_true")
    parser.add_argument("--exercise-mutations",action="store_true")
    args=parser.parse_args(argv)
    if args.remove_owned_startup:
        if args.background or args.exercise_mutations or os.name!="nt":
            parser.error("Invalid startup cleanup mode")
        from .install_lifecycle import remove_owned_startup
        from .core import data_root
        try:
            remove_owned_startup(data_root(),native_startup())
            return 0
        except (OSError,ValueError,RuntimeError):return 1
    if args.production:
        if args.exercise_mutations or os.name!="nt":
            parser.error("Production admission requires Windows and no fixture flags")
        return serve_production(sys.stdin.buffer,sys.stdout.buffer,background=args.background)
    if args.background:
        parser.error("Background admission requires production")
    if not args.exercise_mutations:
        serve(args.profile,sys.stdin.buffer,sys.stdout.buffer)
        return 0
    # Keep arbitrary-path mutation restricted to the dedicated hosted fixture.
    root=args.profile.resolve(strict=True)
    temp=Path(tempfile.gettempdir()).resolve()
    if (os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or
            os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or root.parent!=temp or
            not root.name.startswith("shiftme-webview-fixture-")):
        raise SystemExit("Mutation fixture requires a dedicated hosted temporary profile")
    with exclusive(root/"app.lock"):
        serve(root,sys.stdin.buffer,sys.stdout.buffer,session_factory=native_session,runtime=True)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
