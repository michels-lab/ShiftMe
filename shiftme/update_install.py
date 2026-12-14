"""Explicit, source-bound update preparation, durable backup and installer handoff.
No production signing pin exists today. Never execute a candidate without it.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import sys
import subprocess
import tempfile
from . import __version__
from .archive_publish import new_destination, notify
from .core import load_settings
from .full_backup import export_library, inspect_library, verified_source_identity
from .locking import exclusive
from .updates import HASH, MAX_INSTALLER, RELEASES, SIGNER_SHA256, verify_installer, version, authenticode, installer_identity

@dataclass(frozen=True)
class PreparedUpdate:
    release: object
    installer: Path
    backup: Path
    backup_sha256: str
    profile_identity: str

def eligible(release,signer_pin=SIGNER_SHA256,current=__version__):
    if not isinstance(signer_pin,str) or not HASH.fullmatch(signer_pin):
        raise ValueError("No approved signing identity")
    if release is None or release.state!="available" or version(release.latest)<=version(current):
        raise ValueError("No newer stable release")
    if release.page not in (RELEASES+"/tag/v"+release.latest,RELEASES+"/tag/"+release.latest):
        raise ValueError("Unexpected release origin")
    if release.asset_name not in ("ShiftMe-Setup.exe","ShiftMe-Setup-"+release.latest+".exe"):
        raise ValueError("Unexpected installer name")
    if not isinstance(release.asset_sha256,str) or not HASH.fullmatch(release.asset_sha256) or type(release.asset_size) is not int or not 0<release.asset_size<=MAX_INSTALLER:
        raise ValueError("Missing exact installer metadata")

def safe_dir(path):
    path=Path(path)
    if path.is_symlink() or (hasattr(path,"is_junction") and path.is_junction()):
        raise ValueError("Unsafe update directory")
    return path

def copy_candidate(source,dest,release,progress=None):
    source=Path(source)
    if source.name!=release.asset_name or source.is_symlink() or not source.is_file() or source.stat().st_size!=release.asset_size:
        raise ValueError("Unexpected selected installer")
    h=hashlib.sha256(); count=0
    with source.open("rb") as inp, dest.open("xb") as out:
        while block:=inp.read(1024*1024):
            count+=len(block)
            if count>release.asset_size:
                raise ValueError("Installer exceeds expected size")
            h.update(block); out.write(block)
            notify(progress,"Copiando instalador",count,release.asset_size)
        out.flush(); os.fsync(out.fileno())
    if count!=release.asset_size or h.hexdigest()!=release.asset_sha256:
        raise ValueError("Installer digest or size mismatch")

def prepare(root,release,source,backup,*,signer_pin=SIGNER_SHA256,signature=authenticode,identity=installer_identity,progress=None,current=__version__):
    eligible(release,signer_pin,current)
    root=Path(root).resolve(strict=True)
    backup=new_destination(root,backup)
    if getattr(sys,"frozen",False) and backup.is_relative_to(Path(sys.executable).resolve().parent):
        raise ValueError("Choose a backup outside the installation directory")
    if backup.suffix.casefold()!=".shiftmelibrary":
        raise ValueError("Expected a new .shiftmelibrary backup")
    cache=safe_dir(root/"update-staging")
    cache.mkdir(exist_ok=True)
    if not cache.is_dir():
        raise ValueError("Update staging is unavailable")
    folder=Path(tempfile.mkdtemp(prefix="candidate-",dir=cache))
    candidate=folder/release.asset_name
    try:
        copy_candidate(source,candidate,release,progress)
        notify(progress,"Verificando firma del instalador",0,1)
        verify_installer(candidate,release,signer_pin=signer_pin,signature=signature,identity=identity)
        expected=load_settings(root)
        with exclusive(root/"settings.lock"):
            profile_identity=verified_source_identity(root,expected)
        export_library(root,expected,backup,progress=progress)
        archived,_,digest,archived_identity=inspect_library(backup,with_receipt=True,with_identity=True,progress=progress)
        with exclusive(root/"settings.lock"):
            if archived!=expected or archived_identity!=profile_identity or verified_source_identity(root,expected)!=profile_identity:
                raise ValueError("Profile changed while preparing update; backup preserved")
        notify(progress,"Respaldo verificado e instalador preparado",1,1)
        return PreparedUpdate(release,candidate,backup,digest,profile_identity)
    except BaseException:
        # Remove only files in the newly allocated staging directory. A published
        # user backup remains available even when preparation fails or is canceled.
        candidate.unlink(missing_ok=True)
        folder.rmdir()
        raise

def discard(root,prepared):
    root=Path(root).resolve(strict=True)
    candidate=prepared.installer
    cache=safe_dir(root/"update-staging")
    folder=safe_dir(candidate.parent)
    if folder.parent!=cache or not folder.name.startswith("candidate-") or candidate.name!=prepared.release.asset_name:
        raise ValueError("Unexpected staged installer path")
    if candidate.is_symlink():
        raise ValueError("Unsafe staged installer")
    candidate.unlink(missing_ok=True)
    folder.rmdir()

@contextmanager
def protect_executable(path):
    """Deny write/delete sharing while verifying and opening the Windows image."""
    if os.name!="nt":
        raise ValueError("Windows installer handoff required")
    import ctypes as c
    from ctypes import wintypes as w
    kernel=c.WinDLL("kernel32",use_last_error=True)
    create=kernel.CreateFileW
    create.argtypes=(w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE)
    create.restype=w.HANDLE
    close=kernel.CloseHandle
    close.argtypes=(w.HANDLE,); close.restype=w.BOOL
    handle=create(str(path),0x80000000,1,None,3,0x80,None)
    if handle in (None,c.c_void_p(-1).value):
        raise c.WinError(c.get_last_error())
    try:
        yield
    finally:
        close(handle)

def handoff(root,prepared,*,signer_pin=SIGNER_SHA256,signature=authenticode,identity=installer_identity,protect=protect_executable,launch=subprocess.Popen,current=__version__):
    """Wait for interactive Setup under exclusive app ownership.

    A returned exit code describes the installer process only; it does not
    prove that the new executable or its profile has been accepted. The
    independent backup is retained. No production pin is supplied here.
    """
    eligible(prepared.release,signer_pin,current)
    root=Path(root).resolve(strict=True)
    path=prepared.installer
    cache=safe_dir(root/"update-staging")
    folder=safe_dir(path.parent)
    if folder.parent!=cache or not folder.name.startswith("candidate-") or path.name!=prepared.release.asset_name or path.is_symlink():
        raise ValueError("Unexpected staged installer path")
    with exclusive(root/"app.lock"):
        with exclusive(root/"settings.lock"):
            profile=load_settings(root)
            if verified_source_identity(root,profile)!=prepared.profile_identity:
                raise ValueError("Profile changed since backup; prepare again")
            archived,_,digest,archived_identity=inspect_library(prepared.backup,with_receipt=True,with_identity=True)
            if digest!=prepared.backup_sha256 or archived!=profile or archived_identity!=prepared.profile_identity:
                raise ValueError("Backup changed; prepare again")
            with protect(path):
                verify_installer(path,prepared.release,signer_pin=signer_pin,signature=signature,identity=identity)
                # Setup owns the final confirmation. The app lock remains held
                # until its process exits, without advertising app presence.
                process=launch([str(path)],cwd=str(folder),shell=False)
        return process.wait()
