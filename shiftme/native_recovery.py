"""Non-UI startup recovery review with exact, single-use consent.

The native engine owns the profile lease. Only reviewed alternatives may be
confirmed, and existing recovery primitives revalidate the exact evidence.
No recovery choice is made automatically, including background login.
"""
from dataclasses import dataclass
from pathlib import Path
from .core import load_settings
from .profile_bootstrap import startup_profile
from .recovery import receipt,candidates,restore
from .snapshots import recovery_options,restore_generation
from .derived_repair import inspect_repair,repair_derived

ERRORS=(OSError,ValueError,RuntimeError,KeyError,TypeError)

@dataclass(frozen=True)
class Choice:
    kind: str
    label: str
    settings: object
    expected: dict
    payload: object
    count: int

class NativeRecovery:
    def __init__(self,root):
        self.root=Path(root)
        self.choices=None

    def inspect(self):
        if self.choices is not None:raise ValueError("Review already initialized")
        try:
            startup_profile(self.root)
        except ERRORS:
            pass
        else:
            raise ValueError("Healthy profile does not require startup recovery")
        state=receipt(self.root)
        if "unreadable" in state.values():
            raise ValueError("Damaged preferences cannot be safely preserved")
        rows=[]
        try:
            current=load_settings(self.root)
            plan=inspect_repair(self.root,current.theme) if current.theme!="horizon" else None
            if plan is not None and plan.damaged:
                rows.append(Choice("repair","Reparar imágenes derivadas",current,state.copy(),plan,len(plan.damaged)))
        except ERRORS:
            pass
        for slot,settings,expected in candidates(self.root):
            rows.append(Choice("settings",slot,settings,expected.copy(),slot,0))
        for item,expected in recovery_options(self.root):
            rows.append(Choice("library",item.path.name,item.settings,expected.copy(),item,item.count))
        if receipt(self.root)!=state or any(row.expected!=state for row in rows):
            raise ValueError("Profile changed during recovery review")
        self.choices=tuple(rows)
        return [{"id":i,"kind":row.kind,"label":row.label,"theme":row.settings.theme,
                 "times":list(row.settings.schedule.times),"count":row.count}
                for i,row in enumerate(self.choices)]

    def confirm(self,ident):
        if self.choices is None or type(ident) is not int or not 0<=ident<len(self.choices):
            raise ValueError("Recovery choice was not reviewed")
        row=self.choices[ident]
        # A failed or interrupted confirmation requires a fresh review.
        self.choices=None
        if receipt(self.root)!=row.expected:
            raise ValueError("Profile changed after recovery review")
        if row.kind=="repair":
            repair_derived(self.root,row.payload,row.settings,expected_receipt=row.expected)
        elif row.kind=="settings":
            restore(self.root,row.payload,row.expected)
        elif row.kind=="library":
            restore_generation(self.root,row.payload,row.expected)
        else:
            raise ValueError("Unknown recovery choice")
        settings=startup_profile(self.root)
        if settings.automatic:
            raise ValueError("Recovery did not confirm paused automation")
        return settings
