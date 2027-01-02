"""Single-owner native scheduling with a separate coalescing backup lane."""
from time import sleep

from .desktop_runtime import DesktopRuntime
from .desktop_session import ProfileSession
from .snapshots import create_generation
from .native_events import EVENTS
from .backup_coordinator import BackupCoordinator


class RuntimeProfileSession(ProfileSession):
    def __init__(self, root, settings, display, monitor=None, *, runtime_factory=DesktopRuntime, backup_operation=None):
        super().__init__(root, settings, display, monitor)
        self.backup = {"state": "unchanged"}
        operation=backup_operation or (lambda progress:create_generation(self.root,progress=progress))
        self.backups=BackupCoordinator(operation)
        self.runtime = runtime_factory(root, settings, display, monitor,
                                       backup_requested=self._backup)
        self.last_result = "paused" if not settings.automatic else "waiting"
        self.applied_count = 0
        self.reconcile_count = 0

    def _backup(self):
        """Schedule the latest durable profile, without blocking native RPC."""
        self.backups.request()
        self.backup={"state":"pending"}
        self.backups.start()

    def _poll_backup(self):
        completion=self.backups.poll()
        if completion is not None and completion.revision==self.backups.requested:
            if completion.success:
                count,damaged=completion.value
                self.backup={"state":"verified","count":count,"damaged":damaged}
            else:
                self.backup={"state":"pending","failed":True}
        self.backups.start()

    def drain_backups(self):
        """Drain requested writes without releasing the owning profile lease."""
        while self.backups.outstanding:
            self._poll_backup()
            if self.backups.outstanding:sleep(.025)

    def require_recovery_generation(self):
        """Explicit restore is a destructive-preference boundary, not a timer."""
        self._backup()
        self.drain_backups()
        if self.backup["state"]!="verified" or self.backup.get("count",0)<1:
            raise ValueError("Cannot verify the pre-restore generation")

    def _observe(self, result):
        self.settings = self.runtime.settings
        self.last_result = result.state
        if result.state in ("applied", "reconciled"):
            self.applied_count += 1

    def tick(self):
        self._observe(self.runtime.tick())
        self._poll_backup()

    def status(self):
        self._poll_backup()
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
        changed = self.persist(theme, mode, times)
        self.runtime.settings = self.runtime.persisted = self.settings
        self.runtime.invalidate()
        if changed:self._backup()
        return {"settings":self.settings.encode(),"backup":self.backup}

    def audition(self, theme, mode, phase):
        self._require_settled_pause()
        return super().audition(theme, mode, phase)

    def close(self):
        """Cancel work before mutation and drain a started transaction.
        Never persist a pause just because the host closes normally."""
        self.runtime.begin_close()
        while self.runtime.busy:
            outcome = self.runtime.poll()
            if outcome is not None:self._observe(outcome)
            else:sleep(.025)
            self._poll_backup()
        self.drain_backups()
