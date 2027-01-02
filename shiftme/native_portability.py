"""Native portable collection and backup operations under the shared profile lease.

The browser never chooses paths; the host mediates native file dialogs.
Reviews retain exact archive receipts and the expected paused settings.
"""
from pathlib import Path
from .core import load_settings
from .collection_transport import inspect_selection,add_selection
from .recovery import export_collection
from .full_backup import export_library,inspect_library,import_library
from .personal_worlds import included_root,receipt,inspect_included_one

class NativePortability:
    def __init__(self,session):
        self.session=session
        self.review=None
        self.expected=None
        self.restore_review=None

    def paused(self):
        self.session._require_settled_pause()
        current=load_settings(self.session.root)
        if current!=self.session.settings:raise ValueError("Profile changed")
        return current

    @staticmethod
    def path(value):
        if type(value) is not str:raise ValueError("Expected native path")
        p=Path(value)
        if not p.is_absolute():raise ValueError("Expected absolute path")
        return p

    def inspect(self,value):
        self.cancel()
        expected=self.paused()
        review=inspect_selection([self.path(value)])
        return self._review(review,expected)

    def included(self,filename):
        self.cancel()
        expected=self.paused()
        if type(filename) is not str:raise ValueError("Invalid included world")
        return self._review(inspect_included_one(filename),expected)

    def _review(self,review,expected):
        if self.paused()!=expected:raise ValueError("Profile changed during review")
        self.review,self.expected=review,expected
        return {"collections":[{"id":i,"name":p.name,"source":review.labels[i],
                "phases":[{"phase":x.phase,"dimensions":list(x.dimensions),
                           "render_dimensions":list(x.render_dimensions)} for x in p.phases]}
                for i,p in enumerate(review.previews)]}

    def cancel(self):
        self.review=self.expected=self.restore_review=None
        return {"cancelled":True}

    def commit(self,indices):
        expected=self.paused()
        if self.review is None or expected!=self.expected or type(indices) is not list:
            raise ValueError("Review selection again")
        review=self.review
        self.cancel()
        results=add_selection(self.session.root,review,expected,indices=indices)
        self.session._backup()
        return {"collections":[{"id":r.ident,"name":r.name,"added":r.added} for r in results],
                "backup":self.session.backup}

    def export(self,ident,value):
        expected=self.paused()
        path=self.path(value)
        export_collection(self.session.root,ident,expected,path)
        return {"exported":True,"name":path.name}

    def backup_export(self,value):
        expected=self.paused()
        path=self.path(value)
        if path.suffix.lower()!=".shiftmelibrary":raise ValueError("Expected .shiftmelibrary")
        export_library(self.session.root,expected,path)
        return {"exported":True,"name":path.name}

    def backup_verify(self,value):
        self.paused()
        path=self.path(value)
        settings,names,digest=inspect_library(path,with_receipt=True)
        return {"verified":True,"name":path.name,"collections":list(names),"sha256":digest}

    def backup_review(self,value):
        self.cancel()
        expected=self.paused()
        path=self.path(value)
        settings,names,digest=inspect_library(path,with_receipt=True)
        if self.paused()!=expected:raise ValueError("Profile changed during review")
        self.restore_review=(path,digest,expected)
        return {"verified":True,"name":path.name,"collections":list(names),
                "sha256":digest,"settings":settings.encode(),"restores_paused":True}

    def backup_restore(self):
        expected=self.paused()
        review=self.restore_review
        self.cancel()
        if review is None or review[2]!=expected:
            raise ValueError("Review the exact backup again")
        path,digest,_=review
        # Never overwrite current preferences without a recoverable pre-import
        # generation. The original verified archive is checked again by import.
        if inspect_library(path,with_receipt=True)[2]!=digest:
            raise ValueError("Backup changed after review")
        self.session._backup()
        if self.session.backup["state"]!="verified":
            raise ValueError("Cannot verify the pre-restore generation")
        restored,count=import_library(self.session.root,path,expected,expected_digest=digest)
        self.session.settings=restored
        self.session.runtime.settings=self.session.runtime.persisted=restored
        self.session.runtime.invalidate()
        self.session.last_result="paused"
        self.session._backup()
        return {"restored":True,"count":count,"settings":restored.encode(),
                "backup":self.session.backup}

def included_catalog():
    """Bounded catalog metadata only; no profile writes or artwork decoding."""
    try:
        return {"status":"personal_preview_not_official","worlds":[{"file":row["file"],"name":row["name"]} for row in receipt(included_root())]}
    except (OSError,ValueError,TypeError,KeyError):
        return {"status":"unavailable","worlds":[]}
