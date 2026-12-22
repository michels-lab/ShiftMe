"""Public stable release discovery. No token, telemetry, or unsigned execution."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from http.client import HTTPException
from time import monotonic
from urllib.request import Request, HTTPRedirectHandler, build_opener
from . import __version__
from .core import atomic_bytes
from .windows_signature import authenticode,installer_identity
from .update_transport import Deadline, UpdateTimeout, read_metadata

REPO="michels-lab/ShiftMe"
API="https://api.github.com/repos/"+REPO+"/releases/latest"
RELEASES="https://github.com/"+REPO+"/releases"
MAX_JSON=2*1024*1024
CHECK_SECONDS=18
# The 19 bundled worlds contain ~322 MiB of original compressed artwork.
# Keep a finite transport/verification ceiling with room for the native bundle.
MAX_INSTALLER=512*1024*1024
# No production signing identity has been approved. An empty pin disables
# installer verification and handoff, never becomes an accept-any-signer mode.
SIGNER_SHA256=None
VERSION=re.compile(r"v?(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\Z")
HASH=re.compile(r"[0-9a-f]{64}\Z")

@dataclass(frozen=True)
class Release:
    state: str
    latest: str|None=None
    page: str|None=None
    asset_name: str|None=None
    asset_sha256: str|None=None
    asset_size: int|None=None

def version(value):
    if not isinstance(value,str) or not (m:=VERSION.fullmatch(value)):
        raise ValueError("Unsupported release version")
    return tuple(map(int,m.groups()))

def canonical_version(value):
    """Normalize a stable version without permitting an ambiguous asset name."""
    return ".".join(map(str,version(value)))

def official_setup_name(value):
    """Single naming contract shared by discovery and release build evidence."""
    return "ShiftMe-Setup-v"+canonical_version(value)+".exe"

def release_asset_url(release):
    """Validate the full official metadata at every use, before I/O."""
    if release is None or release.state!="available":
        raise ValueError("No verified stable installer metadata")
    latest=canonical_version(release.latest)
    if release.latest!=latest or release.page not in (
            RELEASES+"/tag/v"+latest, RELEASES+"/tag/"+latest):
        raise ValueError("Unexpected release origin")
    name=official_setup_name(latest)
    if release.asset_name!=name:
        raise ValueError("Unexpected official installer name")
    if (not isinstance(release.asset_sha256,str) or not HASH.fullmatch(release.asset_sha256)
            or type(release.asset_size) is not int or not 0<release.asset_size<=MAX_INSTALLER):
        raise ValueError("Missing exact installer metadata")
    return RELEASES+"/download/"+release.page.rsplit("/",1)[-1]+"/"+name

def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate release field")
        result[key]=value
    return result

def parse_release(obj,current=__version__):
    if not isinstance(obj,dict) or obj.get("draft") is not False or obj.get("prerelease") is not False:
        raise ValueError("Not a stable public release")
    tag=obj.get("tag_name")
    latest=version(tag)
    canonical=canonical_version(tag)
    page=RELEASES+"/tag/"+tag
    if obj.get("html_url")!=page:
        raise ValueError("Unexpected release origin")
    local=version(current)
    if latest<local:
        return Release("ahead",canonical,page)
    if latest==local:
        return Release("current",canonical,page)
    name=official_setup_name(canonical)
    assets=obj.get("assets")
    if not isinstance(assets,list):
        raise ValueError("Missing release asset list")
    candidates=[a for a in assets if isinstance(a,dict) and a.get("name")==name]
    if len(candidates)!=1:
        return Release("available",canonical,page)
    a=candidates[0]
    digest=a.get("digest")
    size=a.get("size")
    url=RELEASES+"/download/"+tag+"/"+name
    if (a.get("state")!="uploaded" or a.get("browser_download_url")!=url
            or type(size) is not int or not 0<size<=MAX_INSTALLER
            or not isinstance(digest,str) or not digest.startswith("sha256:")
            or not HASH.fullmatch(digest[7:])):
        return Release("available",canonical,page)
    result=Release("available",canonical,page,name,digest[7:],size)
    release_asset_url(result)
    return result

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

def check_latest(current=__version__,*,open_url=None,clock=monotonic):
    opener=open_url or build_opener(NoRedirect()).open
    request=Request(API,headers={"Accept":"application/vnd.github+json","User-Agent":"ShiftMe-update-check","X-GitHub-Api-Version":"2022-11-28","Accept-Encoding":"identity"})
    deadline=Deadline.start(CHECK_SECONDS,clock)
    try:
        with opener(request,timeout=deadline.timeout()) as response:
            raw=read_metadata(response,API,MAX_JSON,deadline)
        return parse_release(json.loads(raw.decode("utf-8"),object_pairs_hook=unique),current)
    except HTTPError as exc:
        with exc:
            if exc.code in (403,429):
                return Release("rate_limited")
            return Release("unavailable" if exc.code in (404,503) else "error")
    except UpdateTimeout:
        return Release("timeout")
    except (OSError,URLError,HTTPException,ValueError,TypeError,UnicodeError,AttributeError,RecursionError):
        return Release("error")

def consent_path(root):
    return Path(root)/"updates-consent.json"

def auto_enabled(root):
    path=consent_path(root)
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>256:
            return False
        data=json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique)
        return data=={"schema":1,"automatic_checks":True} and type(data["schema"]) is int and data["automatic_checks"] is True
    except (OSError,ValueError,TypeError):
        return False

def set_auto(root,enabled):
    if type(enabled) is not bool:
        raise ValueError("Explicit boolean consent required")
    path=consent_path(root)
    if path.is_symlink():
        raise ValueError("Unsafe update consent path")
    atomic_bytes(path,(json.dumps({"schema":1,"automatic_checks":enabled})+"\n").encode("utf-8"))

def verify_installer(path,release,*,signer_pin=SIGNER_SHA256,signature=authenticode,identity=installer_identity):
    """Verify a bounded local candidate without executing it.
    A GitHub digest detects corruption; only the independent pinned trusted
    Authenticode signer establishes publisher identity.
    """
    if not isinstance(signer_pin,str) or not HASH.fullmatch(signer_pin):
        raise ValueError("No approved signing identity")
    release_asset_url(release)
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.name!=release.asset_name or p.stat().st_size!=release.asset_size:
        raise ValueError("Installer path/size mismatch")
    def digest():
        h=hashlib.sha256()
        size=0
        with p.open("rb") as stream:
            while block:=stream.read(1024*1024):
                size+=len(block)
                if size>release.asset_size:
                    raise ValueError("Installer grew during verification")
                h.update(block)
        if size!=release.asset_size:
            raise ValueError("Installer size changed")
        return h.hexdigest()
    if digest()!=release.asset_sha256 or signature(p)!=signer_pin:
        raise ValueError("Installer integrity or publisher mismatch")
    expected=".".join(map(str,version(release.latest)))+".0"
    if identity(p)!=("ShiftMe",expected):
        raise ValueError("Installer product/version mismatch")
    if digest()!=release.asset_sha256:
        raise ValueError("Installer final integrity mismatch")
    return release.asset_sha256
