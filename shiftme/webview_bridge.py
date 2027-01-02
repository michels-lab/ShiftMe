"""Bounded JSON line interface to the existing engine; migration validation.

Mutation operations require an explicitly enabled isolated test session.
No scheduler, startup or recovery mutation is exposed by this slice.
Generated thumbnails may be written by the existing verified preview cache.
The profile path is supplied by the native process, never by the web page.
"""
import argparse
import base64
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
import sys
import os
import tempfile
from PIL import Image
from . import __version__
from .core import PHASES,PHASE_LABELS,Settings
from .library import gallery_snapshot
from .profile_bootstrap import startup_profile
from .wallpaper_engine import PreviewRequest,MutationGate,render_preview,OperationCancelled
from .desktop_session import ProfileSession
from .locking import exclusive

MAX_REQUEST=4096
MAX_RESPONSE=4*1024*1024

class Bridge:
    def __init__(self,root,*,session_factory=None):
        self.root=Path(root)
        self.settings=None
        self.themes={}
        self.session_factory=session_factory
        self.session=None

    def dispatch(self,request):
        if type(request) is not dict or type(request.get("id")) is not int or not 0<=request["id"]<2**31:
            raise ValueError("Invalid request")
        op=request.get("op")
        if op=="state":
            if set(request)!={"id","op"}:
                raise ValueError("Unexpected state arguments")
            self.settings=startup_profile(self.root)
            gallery=gallery_snapshot(self.root)
            self.session=(self.session_factory(self.root,self.settings)
                          if self.session_factory is not None else None)
            self.themes={"horizon":{"id":"horizon","name":"Horizonte","phase_count":6}}
            self.themes.update({x.id:{"id":x.id,"name":x.name,"phase_count":x.phase_count} for x in gallery.themes})
            now=datetime.now()
            phase=self.settings.schedule.phase(now)
            next_phase,start,minutes=self.settings.schedule.next_transition(now)
            return {"version":__version__,"settings":self.settings.encode(),
                    "phase":phase,"next_phase":next_phase,"next_time":start,
                    "next_minutes":minutes,"phases":list(PHASES),"labels":PHASE_LABELS,
                    "themes":list(self.themes.values()),"damaged_count":len(gallery.damaged),
                    "editable":self.session is not None and not self.settings.automatic}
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

def serve(root,source,sink,*,session_factory=None):
    bridge=Bridge(root,session_factory=session_factory)
    while True:
        line=source.readline(MAX_REQUEST+1)
        if not line:return
        if len(line)>MAX_REQUEST or not line.endswith(b"\n"):
            raise ValueError("Request framing limit")
        ident=None
        try:
            request=json.loads(line)
            if type(request) is dict and type(request.get("id")) is int:
                ident=request["id"]
            result={"id":ident,"ok":True,"data":bridge.dispatch(request)}
        except (ValueError,OSError,RuntimeError,TypeError,KeyError,OperationCancelled):
            # No paths, arbitrary exception strings or profile contents cross
            # the UI boundary on failure. No fallback to a reset profile.
            result={"id":ident,"ok":False,"error":"No se pudo confirmar la solicitud. Revisa el estado antes de repetirla."}
        data=json.dumps(result,ensure_ascii=True,separators=(",",":")).encode("ascii")+b"\n"
        if len(data)>MAX_RESPONSE:raise ValueError("Response framing limit")
        sink.write(data);sink.flush()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--profile",required=True,type=Path)
    parser.add_argument("--exercise-mutations",action="store_true")
    args=parser.parse_args()
    if not args.exercise_mutations:
        serve(args.profile,sys.stdin.buffer,sys.stdout.buffer)
        return
    # This capability is deliberately inaccessible from a normal user profile.
    root=args.profile.resolve(strict=True)
    temp=Path(tempfile.gettempdir()).resolve()
    if (os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or
            os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or root.parent!=temp or
            not root.name.startswith("shiftme-webview-fixture-")):
        raise SystemExit("Mutation fixture requires a dedicated hosted temporary profile")
    from .windows import apply_wallpaper,primary_display_size,get_wallpaper
    from .display import DisplayAdapter
    from .monitor_wallpaper import MonitorAdapter,native_desktop
    def factory(root,settings):
        return ProfileSession(root,settings,
                              DisplayAdapter(root,apply_wallpaper,primary_display_size,readback=get_wallpaper),
                              MonitorAdapter(root,native_desktop))
    with exclusive(root/"app.lock"):
        serve(root,sys.stdin.buffer,sys.stdout.buffer,session_factory=factory)

if __name__=="__main__":
    main()
