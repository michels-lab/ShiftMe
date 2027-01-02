"""Headless archive worker and cancellation contract; no GUI dependencies."""
from queue import Queue, Empty
from threading import Event, Lock, Thread
from time import monotonic

class PreviewCancelled(ValueError):
    pass

class PreviewJob:
    """One worker, one terminal result; progress replaces rather than queues."""
    def __init__(self,operation,*,cancellable=True):
        self.operation=operation
        self.cancellable=cancellable
        self._cancel=Event()
        self._lock=Lock()
        self._result=Queue(maxsize=1)
        self._progress=("Preparando comprobación",0,1,monotonic())
        self._thread=Thread(target=self._run,name="shiftme-archive-operation")
        self._started=False

    def start(self):
        if self._started:
            raise RuntimeError("Preview already started")
        self._started=True
        self._thread.start()

    def cancel(self):
        if self.cancellable:
            self._cancel.set()

    @property
    def cancelling(self):
        return self._cancel.is_set()

    def report(self,label,done,total):
        if self.cancelling:
            raise PreviewCancelled("Vista previa cancelada")
        with self._lock:
            self._progress=(label,done,max(1,total),monotonic())

    def snapshot(self):
        with self._lock:
            return self._progress

    def _run(self):
        try:
            self.report("Preparando comprobación",0,1)
            value=self.operation(self.report)
            if self.cancelling:
                raise PreviewCancelled("Vista previa cancelada")
            self._result.put((True,value))
        except Exception as exc:
            self._result.put((False,exc))

    def poll(self):
        try:
            result=self._result.get_nowait()
        except Empty:
            return None
        self._thread.join()
        return result

