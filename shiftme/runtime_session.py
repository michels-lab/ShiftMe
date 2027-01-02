"""Single-owner scheduling and profile actions for the isolated native host.

All commands and ticks are serialized by the bridge owner. Wallpaper writes
remain in the native transaction worker. This does not enable a production
profile or bypass the existing native host's fixture-only admission.
"""
from time import monotonic, sleep

from .desktop_runtime import DesktopRuntime
from .desktop_session import ProfileSession
from .snapshots import create_generation
from .native_events import EVENTS


class RuntimeProfileSession(ProfileSession):
    def __init__(self, root, settings, display, monitor=None, *, runtime_factory=DesktopRuntime):
        super().__init__(root, settings, display, monitor)
        self.backup = {"state": "unchanged"}
        self.runtime = runtime_factory(root, settings, display, monitor,
                                       backup_requested=self._backup)
        self.last_result = "paused" if not settings.automatic else "waiting"
        self.applied_count = 0
        self.reconcile_count = 0

    def _backup(self):
        try:
            count, damaged = create_generation(self.root)
            self.backup = {"state": "verified", "count": count, "damaged": damaged}
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            self.backup = {"state": "pending"}

    def _observe(self, result):
        self.settings = self.runtime.settings
        self.last_result = result.state
        if result.state in ("applied", "reconciled"):
            self.applied_count += 1

    def tick(self):
        self._observe(self.runtime.tick())

    def status(self):
        last = self.runtime.scheduler.last
        return {"settings": self.settings.encode(), "state": self.last_result,
                "busy": self.runtime.busy, "applied_phase": last[1] if last else None,
                "backup": self.backup, "applications": self.applied_count,
                "native_reconciliations": self.reconcile_count}

    def native_reconcile(self, events):
        if (type(events) is not list or not events or len(events)>len(EVENTS) or
                any(type(e) is not str or e not in EVENTS for e in events) or
                len(set(events))!=len(events)):
            raise ValueError("Invalid native notification batch")
        if self.settings.automatic:
            self.reconcile_count += 1
            self.runtime.native_reconcile()
            self.last_result = "reconciling"
        return self.status()

    def pause(self):
        self._observe(self.runtime.pause())
        return self.status()

    def resume(self):
        self._observe(self.runtime.resume())
        return self.status()

    def _require_settled_pause(self):
        if self.runtime.busy or self.settings.automatic or self.settings != self.runtime.persisted:
            raise ValueError("Native operation must settle before editing")
        if self.last_result == "profile-conflict":
            raise ValueError("Profile changed; reopen the session")

    def save(self, theme, mode, times):
        self._require_settled_pause()
        result = super().save(theme, mode, times)
        self.runtime.settings = self.runtime.persisted = self.settings
        self.runtime.invalidate()
        self.backup = result["backup"]
        return result

    def audition(self, theme, mode, phase):
        self._require_settled_pause()
        return super().audition(theme, mode, phase)

    def close(self):
        """Cancel work before mutation and drain a started transaction.
        Never persist a pause just because the host closes normally."""
        self.runtime.begin_close()
        deadline = monotonic() + 40
        while self.runtime.busy:
            outcome = self.runtime.poll()
            if outcome is not None:
                self._observe(outcome)
            elif monotonic() >= deadline:
                raise TimeoutError("Native transaction did not drain")
            else:
                sleep(.025)
