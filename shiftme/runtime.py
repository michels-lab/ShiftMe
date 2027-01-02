"""Opt-in reconciliation policy; plans and completions are UI-owned.

The synchronous adapter path remains available for headless use/tests.
The dashboard submits an immutable plan to the wallpaper worker and only
settles it when the worker returns a confirmed outcome.
"""
from dataclasses import dataclass
from datetime import datetime
from time import monotonic
from .core import Settings
from .desktop_guard import CONFLICTS
import math

TICK_SECONDS=10
GAP_SECONDS=45
CLOCK_JUMP_SECONDS=60
MAX_RETRY_SECONDS=120

@dataclass(frozen=True)
class TickResult:
    state: str
    retry_seconds: int=0
    error: str=""

@dataclass(frozen=True)
class TickPlan:
    settings: Settings
    phase: str
    gap: bool

class RuntimeScheduler:
    def __init__(self,controller=None,*,wall=datetime.now,steady=monotonic):
        self.controller,self.wall,self.steady=controller,wall,steady
        self.blocked=False
        self.sample=None
        self.target=None
        self._last=None
        self._pending=None
        self._clear_retry()

    @property
    def last(self):
        return self.controller.last if self.controller is not None else self._last

    @last.setter
    def last(self,value):
        if self.controller is not None:
            self.controller.last=value
        else:
            self._last=value

    def _clear_retry(self):
        self.failures=0
        self.deadline=None
        self.error=""

    def reset(self):
        self._pending=None
        self.blocked=False
        self.last=None
        self.target=None
        self._clear_retry()

    def apply_now(self,settings,now=None):
        if self.controller is None:
            raise RuntimeError("Use the wallpaper transaction engine")
        self.reset()
        return self.controller.tick(settings,now or self.wall(),force=True)

    def plan(self,settings,now=None):
        now=self.wall() if now is None else now
        clock=self.steady()
        previous=self.sample
        self.sample=(now,clock)
        if not settings.automatic:
            self.reset()
            return TickResult("paused")
        if self.blocked:
            return TickResult("conflict")
        phase=settings.schedule.phase(now)
        key=(settings.theme,phase,settings.display_mode)
        gap=False
        if previous is not None:
            elapsed=clock-previous[1]
            wall_elapsed=(now-previous[0]).total_seconds()
            gap=elapsed<0 or elapsed>=GAP_SECONDS or abs(wall_elapsed-elapsed)>=CLOCK_JUMP_SECONDS
        if key!=self.target:
            self._pending=None
            if self.target is not None and key[2]!=self.target[2]:
                self.last=None
            self.target=key
            self._clear_retry()
        if gap:
            self._pending=None
            self.last=None
            if clock<previous[1]:
                self._clear_retry()
        if self.deadline is not None and clock<self.deadline:
            return TickResult("retry",math.ceil(self.deadline-clock),self.error)
        if self.last==key[:2]:
            return TickResult("unchanged")
        self._pending=TickPlan(settings,phase,gap)
        return self._pending

    def settle(self,plan,error=None):
        key=(plan.settings.theme,plan.phase,plan.settings.display_mode)
        # Accept only the current issued object once, even if pause/resume
        # or an A → B → A sequence returned to the same wallpaper key.
        if plan is not self._pending or self.target!=key:
            return TickResult("stale")
        self._pending=None
        if isinstance(error,CONFLICTS):
            self.reset()
            self.blocked=True
            return TickResult("conflict")
        if error is not None:
            self.failures=min(self.failures+1,5)
            delay=min(MAX_RETRY_SECONDS,TICK_SECONDS*(2**self.failures))
            self.deadline=self.steady()+delay
            self.error=str(error)
            return TickResult("retry",delay,self.error)
        self.last=key[:2]
        self._clear_retry()
        return TickResult("reconciled" if plan.gap else "applied")

    def tick(self,settings,now=None):
        plan=self.plan(settings,now)
        if isinstance(plan,TickResult):
            return plan
        if self.controller is None:
            raise RuntimeError("Use plan and settle for asynchronous operation")
        try:
            self.controller.adapter(self.controller.resolve(plan.settings.theme,plan.phase))
        except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
            return self.settle(plan,exc)
        return self.settle(plan)
