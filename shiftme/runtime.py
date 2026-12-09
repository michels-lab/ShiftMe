"""Opt-in current-phase reconciliation after timer gaps; bounded retries."""
from dataclasses import dataclass
from datetime import datetime
from time import monotonic
import math

TICK_SECONDS = 10
GAP_SECONDS = 45
CLOCK_JUMP_SECONDS = 60
MAX_RETRY_SECONDS = 120

@dataclass(frozen=True)
class TickResult:
    state: str
    retry_seconds: int = 0
    error: str = ""

class RuntimeScheduler:
    def __init__(self, controller, *, wall=datetime.now, steady=monotonic):
        self.controller, self.wall, self.steady = controller, wall, steady
        self.sample = None
        self.target = None
        self._clear_retry()

    def _clear_retry(self):
        self.failures = 0
        self.deadline = None
        self.error = ""

    def reset(self):
        self.controller.last = None
        self.target = None
        self._clear_retry()

    def apply_now(self, settings, now=None):
        self.reset()
        return self.controller.tick(settings, now or self.wall(), force=True)

    def tick(self, settings, now=None):
        now = self.wall() if now is None else now
        clock = self.steady()
        previous = self.sample
        self.sample = (now, clock)
        if not settings.automatic:
            self.reset()
            return TickResult("paused")
        key = (settings.theme, settings.schedule.phase(now))
        gap = False
        if previous is not None:
            elapsed = clock - previous[1]
            wall_elapsed = (now - previous[0]).total_seconds()
            gap = elapsed < 0 or elapsed >= GAP_SECONDS or abs(wall_elapsed - elapsed) >= CLOCK_JUMP_SECONDS
        if key != self.target:
            self.target = key
            self._clear_retry()
        if gap:
            self.controller.last = None
            if clock < previous[1]:
                self._clear_retry()
        if self.deadline is not None and clock < self.deadline:
            return TickResult("retry", math.ceil(self.deadline-clock), self.error)
        try:
            changed = self.controller.tick(settings, now)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
            self.failures = min(self.failures + 1, 5)
            delay = min(MAX_RETRY_SECONDS, TICK_SECONDS * (2 ** self.failures))
            self.deadline = self.steady() + delay
            self.error = str(exc)
            return TickResult("retry", delay, self.error)
        self._clear_retry()
        return TickResult("reconciled" if changed and gap else "applied" if changed else "unchanged")
