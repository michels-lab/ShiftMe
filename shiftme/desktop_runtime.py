"""GUI-independent automatic wallpaper coordinator for the native host.

One owner thread calls tick, poll, pause, resume and close. The only worker
owns native application and reports an immutable outcome. It never calls a
browser, Tk, or a profile editor. This class is not activated by the fixture
host yet; integration must retain native display and system notifications.
"""
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from time import monotonic
from .core import save_settings,load_settings
from .desktop_guard import CONFLICTS
from .runtime import RuntimeScheduler,TickPlan,TickResult
from .wallpaper_engine import JobSlot,ApplyRequest,apply_request


class DesktopRuntime:
    def __init__(self,root,settings,display,monitor=None,*,wall=datetime.now,
                 steady=monotonic,operation=apply_request,backup_requested=None):
        self.root=Path(root)
        self.settings=self.persisted=settings
        self.display,self.monitor=display,monitor
        self.wall,self.operation=wall,operation
        self.backup_requested=backup_requested
        self.scheduler=RuntimeScheduler(wall=wall,steady=steady)
        self.job=JobSlot()
        self.epoch=0
        self.context=None
        self.closing=False

    @property
    def busy(self):
        return self.job.busy

    def invalidate(self):
        self.epoch+=1
        self.job.cancel()
        self.scheduler.reset()

    def _backup(self):
        if self.backup_requested is not None:
            self.backup_requested()

    def pause(self):
        # Cancel before any disk I/O. A transaction that already crossed its
        # native mutation boundary may finish, but never reactivate the timer.
        self.settings=replace(self.settings,automatic=False)
        self.invalidate()
        try:
            if self.persisted!=self.settings or not (self.root/"settings.json").exists():
                self.persisted=save_settings(self.root,self.settings,expected=self.persisted)
                self._backup()
            return TickResult("paused")
        except (OSError,ValueError,RuntimeError,KeyError,TypeError):
            return TickResult("paused-unpersisted",error="Automation stopped in this session; preferences were not confirmed.")

    def resume(self):
        if self.closing or self.busy:
            raise RuntimeError("Native operation must settle before resume")
        proposed=replace(self.settings,automatic=True)
        self.persisted=save_settings(self.root,proposed,expected=self.persisted,validate_theme=True)
        self.settings=self.persisted
        self.invalidate()
        self._backup()
        return TickResult("resumed")

    def poll(self):
        outcome=self.job.poll()
        if outcome is None:
            return None
        epoch,plan=self.context
        self.context=None
        # Even an obsolete result indicating desktop interference must stop
        # automation. Never let a new tick overwrite another app's selection.
        if isinstance(outcome.error,CONFLICTS):
            pause=self.pause()
            return TickResult("conflict" if pause.state=="paused" else pause.state)
        if epoch!=self.epoch:
            return TickResult("stale-mutated" if outcome.mutated else "stale")
        if outcome.cancelled:
            self.scheduler.reset()
            return TickResult("cancelled")
        return self.scheduler.settle(plan,outcome.error)

    def tick(self):
        if self.closing:
            return TickResult("closing")
        now=self.wall()
        # Detect external profile modification even before a new plan. The
        # session must not assume a competing write grants automation consent.
        try:
            current=load_settings(self.root)
        except (OSError,ValueError,RuntimeError,KeyError,TypeError):
            current=None
        if current!=self.persisted:
            if self.settings.automatic or (self.context is not None and self.context[0]==self.epoch):
                self.settings=replace(self.settings,automatic=False)
                self.invalidate()
            # A changed profile must not leave a completed worker occupying
            # the single-flight lane indefinitely. Preserve any real native
            # completion even while further automatic plans remain blocked.
            outcome=self.poll()
            return outcome if outcome is not None else TickResult("profile-conflict")
        if self.busy:
            epoch,plan=self.context
            if epoch==self.epoch and (not self.settings.automatic or
                    plan.settings!=self.settings or plan.phase!=self.settings.schedule.phase(now)):
                self.invalidate()
            return self.poll() or TickResult("busy")
        plan=self.scheduler.plan(self.settings,now)
        if isinstance(plan,TickResult):
            return plan
        request=ApplyRequest(plan.settings,plan.phase,self.persisted,automatic=True)
        self.context=(self.epoch,plan)
        try:
            self.job.submit(lambda gate:self.operation(self.root,self.display,self.monitor,
                                                        request,gate,wall=self.wall))
        except Exception:
            self.context=None
            raise
        return TickResult("submitted")

    def native_reconcile(self):
        # The native host owns resume/unlock/display notification batching.
        # No UI repaint or preview request is involved.
        if self.settings.automatic:
            self.invalidate()

    def begin_close(self):
        self.closing=True
        self.invalidate()
