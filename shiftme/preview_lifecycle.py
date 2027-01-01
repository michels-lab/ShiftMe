"""One verified in-memory preview; no disk cache or unbounded frame history."""
from dataclasses import dataclass

@dataclass(frozen=True)
class PreviewKey:
    theme: str
    phase: str
    mode: str
    size: tuple | None
    width: int
    height: int
    revision: int = 0

    @property
    def content(self):
        return self.theme, self.phase, self.mode, self.size, self.revision


class PreviewLifecycle:
    """Track intent separately from the last rendered frame.

    The GUI owns the sole PhotoImage. A worker may finish after hiding or
    changing selection; its generation must still match the visible intent.
    """
    def __init__(self):
        self.visible = False
        self.requested = None
        self.rendered = None
        self.generation = 0
        self.revision = 0

    def invalidate(self):
        self.revision += 1
        self.cancel()

    def cancel(self):
        self.generation += 1
        self.requested = None

    def visibility(self, visible):
        if visible == self.visible:
            return False
        self.visible = visible
        if not visible:
            self.cancel()
        return True

    def request(self, key):
        if not self.visible:
            return "hidden"
        if key == self.requested:
            return "pending"
        if key == self.rendered:
            if self.requested is not None:
                self.cancel()
            return "reuse"
        self.generation += 1
        self.requested = key
        return "render"

    def accepts(self, generation):
        return self.visible and generation == self.generation and self.requested is not None

    def finish(self, generation, success):
        if not self.accepts(generation):
            return False
        if success:
            self.rendered = self.requested
        self.requested = None
        return True
