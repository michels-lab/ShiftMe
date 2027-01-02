"""Shared non-UI startup verification, used by both desktop frontends."""
from pathlib import Path
from .core import Settings,load_settings
from .archive_publish import notify
from .snapshots import inventory
from .full_backup import _all_ids
from .recovery import validate_theme

def startup_profile(root,progress=None):
    """Verify before the scheduler exists; never silently reset lost settings."""
    root=Path(root)
    notify(progress,"Comprobando preferencias",0,1)
    settings=load_settings(root)
    if not (root/"settings.json").exists():
        # A library-only profile legitimately has default settings. Historical
        # nondefault or unreadable generations instead require explicit recovery.
        valid,damaged=inventory(root,progress=progress,decode=True)
        live_count=len(_all_ids(root))
        if damaged or any(item.settings!=Settings() or item.count>live_count for item in valid):
            raise ValueError("Faltan los ajustes principales; existen respaldos históricos. Recuperación requerida.")
    notify(progress,"Comprobando colección activa",0,1)
    check=(lambda:notify(progress,"Comprobando colección activa",0,1)) if progress is not None else None
    validate_theme(root,settings,check=check)
    notify(progress,"Perfil verificado",1,1)
    return settings


