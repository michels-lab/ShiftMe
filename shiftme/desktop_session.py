"""UI-independent profile actions for the WebView2 migration.

The host owns a single profile lease and serializes RPC. Existing persistence,
full collection validation, wallpaper readback and backup generation are reused.
Automatic scheduling is deliberately not enabled by this migration slice.
"""
from dataclasses import replace
from pathlib import Path
from .core import Settings,Schedule,PHASES,save_settings
from .wallpaper_engine import ApplyRequest,MutationGate,apply_request
from .snapshots import create_generation

class ProfileSession:
    def __init__(self,root,settings,display,monitor=None):
        self.root=Path(root)
        self.settings=settings
        self.display=display
        self.monitor=monitor

    def persist(self,theme,mode,times):
        if self.settings.automatic:
            raise ValueError("Automation must remain under the existing runtime")
        if type(times) is not list:
            raise ValueError("Invalid schedule")
        proposed=Settings(Schedule(tuple(times)),theme,False,mode)
        changed=proposed!=self.settings or not (self.root/"settings.json").exists()
        self.settings=save_settings(self.root,proposed,expected=self.settings,
                                    validate_theme=True,write=changed)
        return changed

    def save(self,theme,mode,times):
        changed=self.persist(theme,mode,times)
        backup={"state":"unchanged"}
        if changed:
            try:
                count,damaged=create_generation(self.root)
                backup={"state":"verified","count":count,"damaged":damaged}
            except (OSError,ValueError,RuntimeError,KeyError,TypeError):
                # The committed preferences are not rolled back or reported as
                # failed just because the independent generation failed.
                backup={"state":"pending"}
        return {"settings":self.settings.encode(),"backup":backup}

    def audition(self,theme,mode,phase):
        if self.settings.automatic or phase not in PHASES:
            raise ValueError("Audition requires paused automation")
        selected=replace(self.settings,theme=theme,display_mode=mode)
        apply_request(self.root,self.display,self.monitor,
                      ApplyRequest(selected,phase,self.settings),MutationGate())
        return {"phase":phase,"confirmed":True}
