"""Coalescing automatic generation lane; the GUI owns intent and status."""
from dataclasses import dataclass
from .archive_preview import PreviewJob

@dataclass(frozen=True)
class Completion:
    revision: int
    success: bool
    value: object

class BackupCoordinator:
    """Exactly one non-daemon writer; at most one latest follow-up intent.

    Requests are not a queue of profile snapshots. The generation worker
    captures the current committed profile when started. A superseded
    result never represents the latest requested backup.
    """
    def __init__(self,operation):
        self.operation=operation
        self.requested=0
        self.started=0
        self.job=None

    @property
    def pending(self):
        return self.requested>self.started

    @property
    def busy(self):
        return self.job is not None

    @property
    def outstanding(self):
        return self.busy or self.pending

    def request(self):
        self.requested+=1
        return self.requested

    def start(self):
        if self.busy or not self.pending:
            return False
        revision=self.requested
        job=PreviewJob(self.operation,cancellable=False)
        job.start()
        self.job=job
        self.started=revision
        return True

    def progress(self):
        return self.job.snapshot() if self.job is not None else None

    def poll(self):
        if self.job is None:
            return None
        result=self.job.poll()
        if result is None:
            return None
        self.job=None
        success,value=result
        return Completion(self.started,success,value)
