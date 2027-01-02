"""Bounded JSON line interface to the existing engine; migration validation.

No settings, wallpaper, startup or recovery mutation is exposed by this slice.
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
from PIL import Image
from . import __version__
from .core import PHASES,PHASE_LABELS,Settings
from .library import gallery_snapshot
from .profile_bootstrap import startup_profile
from .wallpaper_engine import PreviewRequest,MutationGate,render_preview

MAX_REQUEST=4096
MAX_RESPONSE=4*1024*1024

class Bridge:
    def __init__(self,root):
        self.root=Path(root)
        self.settings=None
        self.themes={}

    def dispatch(self,request):
        if type(request) is not dict or type(request.get("id")) is not int or not 0<=request["id"]<2**31:
            raise ValueError("Invalid request")
        op=request.get("op")
        if op=="state":
            if set(request)!={"id","op"}:
                raise ValueError("Unexpected state arguments")
            self.settings=startup_profile(self.root)
            gallery=gallery_snapshot(self.root)
            self.themes={"horizon":{"id":"horizon","name":"Horizonte","phase_count":6}}
            self.themes.update({x.id:{"id":x.id,"name":x.name,"phase_count":x.phase_count} for x in gallery.themes})
            now=datetime.now()
            phase=self.settings.schedule.phase(now)
            next_phase,start,minutes=self.settings.schedule.next_transition(now)
            return {"version":__version__,"settings":self.settings.encode(),
                    "phase":phase,"next_phase":next_phase,"next_time":start,
                    "next_minutes":minutes,"labels":PHASE_LABELS,
                    "themes":list(self.themes.values()),"damaged_count":len(gallery.damaged)}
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
                probe=MonitorAdapter(self.root,native_desktop()).monitors
            raw=render_preview(self.root,PreviewRequest(theme,phase,mode,None,height,probe,width),MutationGate())
            with Image.open(BytesIO(raw),formats=["PPM"]) as image:
                if image.width>width or image.height>height:
                    raise ValueError("Preview exceeded requested dimensions")
                output=BytesIO()
                image.save(output,format="PNG")
            return {"theme":theme,"phase":phase,"mode":mode,"png":base64.b64encode(output.getvalue()).decode("ascii")}
        raise ValueError("Unsupported operation")

def serve(root,source,sink):
    bridge=Bridge(root)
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
        except (ValueError,OSError,RuntimeError,TypeError,KeyError):
            # No paths, arbitrary exception strings or profile contents cross
            # the UI boundary on failure. No fallback to a reset profile.
            result={"id":ident,"ok":False,"error":"No se pudo verificar o preparar la solicitud. Los datos originales no se modificaron."}
        data=json.dumps(result,ensure_ascii=True,separators=(",",":")).encode("ascii")+b"\n"
        if len(data)>MAX_RESPONSE:raise ValueError("Response framing limit")
        sink.write(data);sink.flush()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--profile",required=True,type=Path)
    args=parser.parse_args()
    serve(args.profile,sys.stdin.buffer,sys.stdout.buffer)

if __name__=="__main__":
    main()
