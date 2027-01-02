"""Nonblocking native stable-update discovery; no download or execution."""
from dataclasses import asdict
from threading import Lock,Thread
from .updates import Release,check_latest,auto_enabled,set_auto

class NativeUpdateDiscovery:
    def __init__(self,root,*,checker=check_latest):
        self.root=root
        self.checker=checker
        self.lock=Lock()
        self.result=Release("idle")
        self.busy=False
        self.initialized=False

    def status(self):
        with self.lock:
            return {"busy":self.busy,"release":asdict(self.result),
                    "automatic_checks":auto_enabled(self.root),
                    "install_enabled":False}

    def initialize(self):
        if not self.initialized:
            self.initialized=True
            if auto_enabled(self.root):self.start()
        return self.status()

    def start(self):
        with self.lock:
            if not self.busy:
                self.busy=True
                self.result=Release("checking")
                Thread(target=self._check,name="ShiftMeUpdateDiscovery",daemon=True).start()
        return self.status()

    def consent(self,enabled):
        set_auto(self.root,enabled)
        return self.start() if enabled else self.status()

    def _check(self):
        try:
            result=self.checker()
            if not isinstance(result,Release):raise ValueError("Invalid release result")
        except Exception:
            result=Release("error")
        with self.lock:
            self.result=result
            self.busy=False
