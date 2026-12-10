"""Public stable release discovery. No token, telemetry, or unsigned execution."""
from dataclasses import dataclass
import hashlib
import base64
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener
from . import __version__
from .core import atomic_bytes

REPO="michels-lab/ShiftMe"
API="https://api.github.com/repos/"+REPO+"/releases/latest"
RELEASES="https://github.com/"+REPO+"/releases"
MAX_JSON=2*1024*1024
MAX_INSTALLER=250*1024*1024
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
    canonical=".".join(map(str,latest))
    page=RELEASES+"/tag/"+tag
    if obj.get("html_url")!=page:
        raise ValueError("Unexpected release origin")
    if latest<=version(current):
        return Release("current",canonical,page)
    names={"ShiftMe-Setup.exe","ShiftMe-Setup-"+canonical+".exe"}
    assets=obj.get("assets")
    if not isinstance(assets,list):
        raise ValueError("Missing release asset list")
    candidates=[a for a in assets if isinstance(a,dict) and a.get("name") in names]
    if len(candidates)!=1:
        return Release("available",canonical,page)
    a=candidates[0]
    name=a["name"]
    digest=a.get("digest")
    size=a.get("size")
    url=RELEASES+"/download/"+tag+"/"+name
    if (a.get("state")!="uploaded" or a.get("browser_download_url")!=url
            or type(size) is not int or not 0<size<=MAX_INSTALLER
            or not isinstance(digest,str) or not digest.startswith("sha256:")
            or not HASH.fullmatch(digest[7:])):
        return Release("available",canonical,page)
    return Release("available",canonical,page,name,digest[7:],size)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

def check_latest(current=__version__,*,open_url=None):
    opener=open_url or build_opener(NoRedirect()).open
    request=Request(API,headers={"Accept":"application/vnd.github+json","User-Agent":"ShiftMe-update-check","X-GitHub-Api-Version":"2022-11-28"})
    try:
        with opener(request,timeout=8) as response:
            raw=response.read(MAX_JSON+1)
        if len(raw)>MAX_JSON:
            raise ValueError("Release response too large")
        return parse_release(json.loads(raw.decode("utf-8"),object_pairs_hook=unique),current)
    except HTTPError as exc:
        return Release("unavailable" if exc.code in (404,403,429,503) else "error")
    except (OSError,URLError,ValueError,TypeError,UnicodeError):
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

def encoded_powershell(script):
    """Windows PowerShell requires UTF-16LE for EncodedCommand."""
    return base64.b64encode(script.encode("utf-16le")).decode("ascii")


def powershell_read(path,script):
    """Use the OS PowerShell binary and preserve argument boundaries."""
    if os.name!="nt":
        raise ValueError("Windows installer verification required")
    import ctypes as c
    from ctypes import wintypes as w
    kernel=c.WinDLL("kernel32",use_last_error=True)
    query=kernel.GetSystemDirectoryW
    query.argtypes=(w.LPWSTR,w.UINT)
    query.restype=w.UINT
    buf=c.create_unicode_buffer(32768)
    n=query(buf,len(buf))
    if not 0<n<len(buf):
        raise OSError("Windows system directory unavailable")
    executable=Path(buf.value)/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    if not executable.is_file():
        raise OSError("Windows PowerShell unavailable")
    env={**os.environ,"SHIFTME_VERIFY_PATH":str(Path(path).resolve(strict=True))}
    command="$ErrorActionPreference='Stop'; [Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false); "+script
    args=[str(executable),"-NoLogo","-NoProfile","-NonInteractive","-EncodedCommand",encoded_powershell(command)]
    result=subprocess.run(args,env=env,capture_output=True,encoding="utf-8-sig",errors="replace",timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode!=0:
        detail=" ".join(result.stderr.split())[:400]
        raise ValueError("Windows verification failed (exit "+str(result.returncode)+"): "+detail)
    if len(result.stdout)>8192:
        raise ValueError("Unexpected Windows verifier response")
    return json.loads(result.stdout,object_pairs_hook=unique)


def authenticode(path):
    """Require trusted OS signature status and cert SHA-256, never execute."""
    result=powershell_read(path,"$s=Get-AuthenticodeSignature -LiteralPath $env:SHIFTME_VERIFY_PATH; $pin=$null; if ($s.Status -eq 'Valid' -and $null -ne $s.SignerCertificate) { $h=[System.Security.Cryptography.SHA256]::Create(); try { $pin=([BitConverter]::ToString($h.ComputeHash($s.SignerCertificate.RawData))).Replace('-','').ToLowerInvariant() } finally { $h.Dispose() } }; @{status=$s.Status.ToString(); pin=$pin} | ConvertTo-Json -Compress")
    if not isinstance(result,dict) or set(result)!={"status","pin"} or result["status"]!="Valid" or not isinstance(result["pin"],str) or not HASH.fullmatch(result["pin"]):
        raise ValueError("Windows did not establish a valid trusted Authenticode signature")
    return result["pin"]


def installer_identity(path):
    """Read the PE version resource without executing the candidate."""
    data=powershell_read(path,"$v=[System.Diagnostics.FileVersionInfo]::GetVersionInfo($env:SHIFTME_VERIFY_PATH); @{product=$v.ProductName; version=('{0}.{1}.{2}.{3}' -f $v.FileMajorPart,$v.FileMinorPart,$v.FileBuildPart,$v.FilePrivatePart)} | ConvertTo-Json -Compress")
    if not isinstance(data,dict) or set(data)!={"product","version"}:
        raise ValueError("Invalid installer identity")
    return data["product"],data["version"]


def verify_installer(path,release,*,signer_pin=SIGNER_SHA256,signature=authenticode,identity=installer_identity):
    """Verify a bounded local candidate without executing it.
    A GitHub digest detects corruption; only the independent pinned trusted
    Authenticode signer establishes publisher identity.
    """
    if not isinstance(signer_pin,str) or not HASH.fullmatch(signer_pin):
        raise ValueError("No approved signing identity")
    if release.state!="available" or not release.asset_sha256 or not HASH.fullmatch(release.asset_sha256) or type(release.asset_size) is not int or not 0<release.asset_size<=MAX_INSTALLER:
        raise ValueError("No verified stable installer metadata")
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
    if identity(p)!=("ShiftMe",expected) or digest()!=release.asset_sha256:
        raise ValueError("Installer product/version or final integrity mismatch")
    return release.asset_sha256
