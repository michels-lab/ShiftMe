"""Detached native collection editor using the existing immutable draft contract."""
import base64
from io import BytesIO
from pathlib import Path
from PIL import Image
from .core import PHASES,load_settings
from .library import create_theme
from .locking import exclusive
from .theme_draft import ThemeDraft

class NativeDraft:
    def __init__(self,session):
        self.session=session
        self.draft=None
        self.previous=None

    def _paused(self):
        self.session._require_settled_pause()
        if load_settings(self.session.root)!=self.session.settings:
            raise ValueError("Profile changed")

    def _require(self):
        self._paused()
        if self.draft is None:raise ValueError("Open a draft first")
        return self.draft

    def begin(self,source=None):
        self._paused()
        if self.draft is not None:raise ValueError("Cancel current draft first")
        self.draft=ThemeDraft() if source is None else ThemeDraft.duplicate(self.session.root,source)
        self.previous=None
        return self.view()

    def pick(self,phase,path):
        draft=self._require()
        p=Path(path)
        if not p.is_absolute():raise ValueError("Native selection must be absolute")
        items=ThemeDraft.read_batch({phase:p})
        self.previous=dict(draft.images)
        draft.apply_batch(items)
        return self.view()

    def batch(self,assignment):
        draft=self._require()
        if type(assignment) is not dict or set(assignment)!=set(PHASES):
            raise ValueError("Explicit assignment of all six phases required")
        if any(type(p) is not str or not Path(p).is_absolute() for p in assignment.values()):
            raise ValueError("Native selection must contain absolute paths")
        items=ThemeDraft.read_batch(assignment)
        self.previous=dict(draft.images)
        draft.apply_batch(items)
        return self.view()

    def undo(self):
        draft=self._require()
        if self.previous is None:raise ValueError("No draft change to undo")
        draft.images=self.previous
        self.previous=None
        return self.view()

    def clear(self,phase):
        draft=self._require()
        before=dict(draft.images)
        draft.clear(phase)
        if draft.images!=before:self.previous=before
        return self.view()

    def swap(self,first,second):
        draft=self._require()
        before=dict(draft.images)
        draft.swap(first,second)
        self.previous=before
        return self.view()

    def cancel(self):
        self.draft=None
        self.previous=None
        return {"cancelled":True}

    def view(self):
        draft=self._require()
        rows=[]
        for phase in PHASES:
            item=draft.images.get(phase)
            if item is None:
                rows.append({"phase":phase})
                continue
            with Image.open(BytesIO(item.thumbnail),formats=["PPM"]) as image:
                out=BytesIO()
                image.save(out,format="PNG")
            rows.append({"phase":phase,"label":item.label,"dimensions":list(item.dimensions),
                         "png":base64.b64encode(out.getvalue()).decode("ascii")})
        return {"name":draft.name,"images":rows,"complete":set(draft.images)==set(PHASES),"can_undo":self.previous is not None}

    def commit(self,name):
        draft=self._require()
        if type(name) is not str:raise ValueError("Invalid name")
        draft.name=name
        frozen=draft.freeze()
        # Same lock as existing editors, with an explicit expectation check.
        with exclusive(Path(self.session.root)/"settings.lock"):
            if load_settings(self.session.root)!=self.session.settings:
                raise ValueError("Profile changed before collection commit")
            ident=create_theme(self.session.root,frozen.name,dict(frozen.images))
        self.draft=None
        self.previous=None
        self.session._backup()
        return {"id":ident,"name":frozen.name,"backup":self.session.backup}
