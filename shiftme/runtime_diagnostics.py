"""Bounded session-only diagnostics: no telemetry, filenames, identity or images."""
from collections import deque
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys
import tempfile
from time import monotonic
from . import __version__
from .archive_publish import new_destination,publish_new
from .core import PHASES

EVENTS=frozenset(("session-start","tray-ready","tray-unavailable","native-resume",
    "native-display-change","native-session-unlock","geometry-change","manual-applied","manual-failed",
    "pause","resume","desktop-conflict","timer-applied","timer-reconciled","timer-retry","timer-error",
    "preview-applied","preview-failed"))
MAX_EVENTS=128
MODES={"system","fit","fill","fit_all","fill_all"}
STARTUP={"on","off","conflict","unavailable"}

class Journal:
    def __init__(self,*,wall=lambda:datetime.now(timezone.utc),steady=monotonic):
        self.wall,self.steady=wall,steady
        self.start=steady()
        self.events=deque(maxlen=MAX_EVENTS)
        self.dropped=0
        self.last=None

    def record(self,event,settings,*,background=None,phase_override=None):
        if event not in EVENTS:
            raise ValueError("Unknown diagnostics event")
        now=self.wall()
        if now.tzinfo is None:
            raise ValueError("Diagnostic clock must be timezone-aware")
        if phase_override is not None and event not in ("preview-applied","preview-failed",
                "desktop-conflict","manual-applied","manual-failed","timer-applied","timer-reconciled","timer-retry","timer-error"):
            raise ValueError("Phase override is reserved for actual wallpaper attempts")
        phase=settings.schedule.phase(now.astimezone()) if phase_override is None else phase_override
        mode=settings.display_mode
        if phase not in PHASES or mode not in MODES or type(settings.automatic) is not bool:
            raise ValueError("Invalid diagnostic state")
        row={"event":event,"utc":now.astimezone(timezone.utc).isoformat(timespec="seconds"),
             "elapsed_s":max(0,int(self.steady()-self.start)),"phase":phase,
             "automatic":settings.automatic,"mode":mode}
        if event=="session-start":
            row["background_requested"]=bool(background)
        # Deduplicate consecutive repeated retry/errors, but retain every native
        # reconciliation batch reason and every actual applied wallpaper.
        key=(event,phase,mode,settings.automatic)
        if event in ("timer-retry","timer-error") and key==self.last:
            return
        self.last=key
        if len(self.events)==MAX_EVENTS:
            self.dropped+=1
        self.events.append(row)

    def snapshot(self,settings,*,startup="unavailable",tray=False,monitors=None):
        if startup not in STARTUP:
            startup="unavailable"
        # The monitor report is produced by MonitorAdapter.diagnostics; it
        # contains geometry and compatibility only, never device identifiers.
        windows_build=sys.getwindowsversion().build if os.name=="nt" else None
        return {"schema":"shiftme-session-diagnostics-v1","app_version":__version__,
            "windows_build":windows_build,"scope":"session observations; physical acceptance not certified",
            "current":{"automatic":settings.automatic,"mode":settings.display_mode,
                       "startup":startup,"tray_ready":bool(tray)},
            "monitors":monitors,"dropped_events":self.dropped,
            "events":[dict(row) for row in self.events]}

def export_report(root,destination,report):
    dest=new_destination(root,destination)
    if dest.suffix.casefold()!=".json":
        raise ValueError("Elige un archivo JSON nuevo")
    raw=(json.dumps(report,ensure_ascii=True,indent=2)+"\n").encode("utf-8")
    if len(raw)>128*1024:
        raise ValueError("Diagnostic report exceeds limit")
    fd,tmp=tempfile.mkstemp(prefix=".shiftme-diagnostic-",dir=dest.parent)
    try:
        with os.fdopen(fd,"wb") as out:
            out.write(raw); out.flush(); os.fsync(out.fileno())
        if Path(tmp).read_bytes()!=raw:
            raise ValueError("Diagnostic readback mismatch")
        publish_new(tmp,dest)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return dest
