"""Detached rendering and single-flight wallpaper transactions.

The UI owns intent, the worker owns computation and native mutation.
A cancellation gate linearizes pause/close against the first OS write.
No worker touches Tk, mutable settings, or the scheduler.
"""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from io import BytesIO
from PIL import Image
from queue import Queue,Empty
from threading import Thread,Lock
from .core import PHASES,Settings,load_settings
from .art import scene,preview_ppm
from .library import activation_bitmap
from .thumbnail_cache import preview_source, SMALL_SIDE, SIDE
from .display import framed_preview_ppm
from .monitor_wallpaper import ALL_MODES
from .monitor_preview import monitor_sheet
from typing import Callable
from .windows import primary_display_size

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
    size: tuple|None
    height: int
    monitor_probe: Callable|None=None
    width: int=560

@dataclass(frozen=True)
class ApplyRequest:
    settings: Settings
    phase: str
    expected: Settings
    size: tuple|None=None
    automatic: bool=False

def builtin_bitmap(phase):
    return scene(phase)

def verified_source(root,request,gate):
    """Capture immutable, hash-bound bytes without blocking profile writes.

    Published collections are immutable. A read-only snapshot must not hold
    the profile write lock while decoding/validating a large collection:
    an immediate safety pause can persist and cancel preparation meanwhile.
    The mutation boundary checks the persisted profile again.
    """
    gate.check()
    if request.phase not in PHASES:
        raise ValueError("Invalid phase")
    if load_settings(root)!=request.expected:
        raise ValueError("Las preferencias cambiaron; vuelve a abrir ShiftMe.")
    raw=(builtin_bitmap(request.phase) if request.settings.theme=="horizon"
         else activation_bitmap(root,request.settings.theme,request.phase,check=gate.check))
    gate.check()
    return raw

def preview_cache_side(request):
    # Fit/system do not need high-resolution intermediates in small wells.
    # Fill modes may crop a narrow part of the source, so retain the larger tier.
    return SIDE if max(request.width,request.height)>SMALL_SIDE or request.mode in ("fill","fill_all") else SMALL_SIDE


def render_preview(root,request,gate):
    gate.check()
    if request.theme=="horizon":
        # Generate at the source's aspect, not at full wallpaper resolution.
        # Keep original wallpaper generation independent from preview memory.
        data=scene(request.phase,960,540)
    else:
        data=preview_source(root,request.theme,request.phase,gate.check,side=preview_cache_side(request))
    gate.check()
    if request.mode in ALL_MODES:
        sheet=monitor_sheet(data,request.mode,max(130,min(285,request.height)),request.monitor_probe,gate)
        with Image.open(BytesIO(sheet)) as image:
            # The multi-monitor panel's intrinsic geometry remains unchanged;
            # fit its rendered pixels to the measured preview well.
            image.thumbnail((request.width,request.height),Image.Resampling.LANCZOS)
            output=BytesIO()
            image.save(output,format="PPM")
            return output.getvalue()
    mode=request.mode
    size=request.size
    if mode!="system" and size is None:
        size=primary_display_size()
    if mode=="system":
        result=preview_ppm(data,request.width,request.height)
    else:
        result=framed_preview_ppm(data,size,mode,request.width,request.height)
    gate.check()
    return result

def apply_request(root,display,monitor,request,gate,*,wall=datetime.now):
    gate.check()
    settings=request.settings
    # Sample before potentially long collection verification and decoding.
    per_monitor=settings.display_mode in ALL_MODES
    target=monitor if per_monitor else display
    if target is None:
        raise ValueError("La adaptación por monitor requiere Windows.")
    baseline=target.snapshot()
    raw=verified_source(root,request,gate)
    def begin():
        # Bind to persisted preferences even for a paused one-off audition.
        if load_settings(root)!=request.expected:
            raise ValueError("Las preferencias cambiaron; vuelve a abrir ShiftMe.")
        if request.automatic and settings.schedule.phase(wall())!=request.phase:
            raise OperationCancelled()
        gate.begin()
    if per_monitor:
        return monitor.apply_bitmap(raw,settings.display_mode,before_apply=begin,baseline=baseline)
    return display.apply_bitmap(raw,settings.display_mode,size=request.size,before_apply=begin,baseline=baseline)
