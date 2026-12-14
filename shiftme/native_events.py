"""One bounded batch for related native desktop lifecycle notifications."""
EVENTS=("system-resume","session-unlock","display-change")
BATCH_MS=250


class NativeEventBatch:
    def __init__(self):
        self.pending=set()

    def receive(self,event):
        if event not in EVENTS:
            raise ValueError("Unknown native reconciliation event")
        first=not self.pending
        self.pending.add(event)
        return first

    def take(self):
        events=tuple(event for event in EVENTS if event in self.pending)
        self.pending.clear()
        return events
