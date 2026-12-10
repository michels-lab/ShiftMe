"""Detached rendering and single-flight wallpaper transactions.

The UI owns intent, the worker owns computation and native mutation.
A cancellation gate linearizes pause/close against the first OS write.
No worker touches Tk, mutable settings, or the scheduler.
"""
from dataclasses import dataclass
from pathlib import Path
from queue import Queue,Empty
from threading import Thread,Lock
from .core import PHASES,Settings,read_bmp,atomic_bytes,load_settings
from .art import scene,preview_ppm
from .library import preview_bitmap,image_path
from .display import preview as display_preview
from .monitor_wallpaper import ALL_MODES,safe_folder

class OperationCancelled(Exception):
    pass

class MutationGate:
    def __init__(self):
        self._lock=Lock()
        self._cancelled=False
        self._started=False

    def cancel(self):
        with self._lock:
            self._cancelled=True
            return not self._started

    def check(self):
        with self._lock:
            if self._cancelled and not self._started:
                raise OperationCancelled()

    def begin(self):
        with self._lock:
            if self._cancelled:
                raise OperationCancelled()
            if self._started:
                raise RuntimeError("Wallpaper transaction already started")
            self._started=True

    @property
    def started(self):
        with self._lock:
            return self._started

@dataclass(frozen=True)
class Outcome:
    ticket: int
    value: object=None
    error: Exception|None=None
    cancelled: bool=False
    mutated: bool=False

class JobSlot:
    """At most one worker and one terminal result; no unbounded job queue."""
    def __init__(self):
        self.thread=None
        self.gate=None
        self.results=Queue(maxsize=1)
        self.ticket=0

    @property
    def busy(self):
        return self.thread is not None

    def submit(self,operation):
        if self.busy:
            raise RuntimeError("Wallpaper worker is busy")
        self.ticket+=1
        ticket=self.ticket
        gate=MutationGate()
        self.gate=gate
        results=self.results
        def run():
            try:
                gate.check()
                value=operation(gate)
                outcome=Outcome(ticket,value,mutated=gate.started)
            except OperationCancelled:
                outcome=Outcome(ticket,cancelled=True,mutated=gate.started)
            except Exception as exc:
                # Strip worker traceback references before crossing threads.
                outcome=Outcome(ticket,error=exc.with_traceback(None),mutated=gate.started)
            results.put(outcome)
        self.thread=Thread(target=run,name="ShiftMeWallpaper",daemon=False)
        self.thread.start()
        return ticket

    def cancel(self):
        if self.gate is not None:
            return self.gate.cancel()
        return True

    def poll(self):
        if not self.busy:
            return None
        try:
            result=self.results.get_nowait()
        except Empty:
            return None
        self.thread.join()
        self.thread=self.gate=None
        return result

@dataclass(frozen=True)
class PreviewRequest:
    theme: str
    phase: str
    mode: str
    size: tuple
    height: int

@dataclass(frozen=True)
class ApplyRequest:
    settings: Settings
    phase: str
    expected: Settings
    size: tuple|None=None

def source_path(root,theme,phase):
    if phase not in PHASES:
        raise ValueError("Invalid phase")
    if theme!="horizon":
        return image_path(root,theme,phase,complete=True)
    cache=safe_folder(Path(root)/"generated")
    path=cache/("v2-"+phase+".bmp")
    if path.is_symlink():
        raise ValueError("Unsafe generated wallpaper path")
    try:
        read_bmp(path)
    except (OSError,ValueError):
        atomic_bytes(path,scene(phase))
    return path

def render_preview(root,request,gate):
    gate.check()
    if request.theme=="horizon":
        # Built-in previews are pure reads/computation, not cache writes.
        data=scene(request.phase,560,315)
    else:
        data=preview_bitmap(root,request.theme,request.phase)
    gate.check()
    data=display_preview(data,request.size,ALL_MODES.get(request.mode,request.mode))
    gate.check()
    return preview_ppm(data,560,request.height)

def apply_request(root,display,monitor,request,gate):
    gate.check()
    settings=request.settings
    path=source_path(root,settings.theme,request.phase)
    gate.check()
    def begin():
        # Bind to persisted preferences even for a paused one-off audition.
        if load_settings(root)!=request.expected:
            raise ValueError("Las preferencias cambiaron; vuelve a abrir ShiftMe.")
        gate.begin()
    if settings.display_mode in ALL_MODES:
        if monitor is None:
            raise ValueError("La adaptación por monitor requiere Windows.")
        monitor.apply(path,settings.display_mode,before_apply=begin)
    else:
        display.apply(path,settings.display_mode,size=request.size,before_apply=begin)
