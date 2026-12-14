"""Bounded anonymous retrieval of an exact public stable release asset.

Only called by explicit update preparation after production pin eligibility.
Never launches an executable; the common installer verifier is mandatory next.
"""
import hashlib
from http.client import HTTPException
import os
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from .archive_publish import notify
from .updates import NoRedirect, RELEASES

CDN_HOSTS=frozenset(("release-assets.githubusercontent.com","objects.githubusercontent.com"))
REDIRECT_CODES=frozenset((301,302,303,307,308))
MAX_REDIRECTS=3
MAX_SECONDS=300
CHUNK=64*1024


def release_url(release):
    return RELEASES+"/download/"+release.page.rsplit("/",1)[-1]+"/"+release.asset_name


def allowed_redirect(url):
    if (not isinstance(url,str) or not 1<=len(url)<=8192 or
            any(ord(c)<=32 or ord(c)>=127 for c in url) or "\\" in url):
        raise ValueError("Redirección de descarga no permitida.")
    parsed=urlsplit(url)
    if (parsed.scheme!="https" or parsed.netloc not in CDN_HOSTS
            or not parsed.path.startswith("/") or parsed.fragment):
        raise ValueError("Redirección de descarga no permitida.")
    return url


def download_candidate(dest,release,progress=None,*,open_url=None,clock=monotonic):
    """Write exactly the expected bytes to a new private staging path.

    The caller owns the directory and removes incomplete files on any error.
    Redirects are handled explicitly; credentials, arbitrary URLs and
    automatic redirects are not accepted. Do not disclose signed CDN URLs.
    """
    opener=open_url or build_opener(NoRedirect()).open
    url=release_url(release)
    deadline=clock()+MAX_SECONDS
    notify(progress,"Conectando con el canal oficial",0,release.asset_size)
    for hop in range(MAX_REDIRECTS+1):
        if clock()>=deadline:
            raise ValueError("Se agotó el tiempo de descarga.")
        request=Request(url,headers={"User-Agent":"ShiftMe-update-download",
            "Accept":"application/octet-stream","Accept-Encoding":"identity"})
        try:
            response=opener(request,timeout=8)
        except HTTPError as exc:
            with exc:
                if exc.code not in REDIRECT_CODES or hop==MAX_REDIRECTS:
                    raise ValueError("No se pudo descargar el instalador oficial.") from None
                locations=exc.headers.get_all("Location",[]) if exc.headers else []
                if len(locations)!=1:
                    raise ValueError("Redirección de descarga ambigua.")
                url=allowed_redirect(locations[0])
                continue
        except (OSError,URLError):
            raise ValueError("No se pudo conectar con el canal oficial.") from None
        with response:
            if response.geturl()!=url or response.status!=200:
                raise ValueError("Respuesta de descarga inesperada.")
            encodings=response.headers.get_all("Content-Encoding",[])
            if encodings and encodings!=["identity"]:
                raise ValueError("Codificación de descarga inesperada.")
            lengths=response.headers.get_all("Content-Length",[])
            if lengths and (len(lengths)!=1 or lengths[0]!=str(release.asset_size)):
                raise ValueError("Tamaño anunciado del instalador incorrecto.")
            count=0
            digest=hashlib.sha256()
            read=getattr(response,"read1",response.read)
            with dest.open("xb") as output:
                while True:
                    if clock()>=deadline:
                        raise ValueError("Se agotó el tiempo de descarga.")
                    try:
                        block=read(min(CHUNK,release.asset_size-count+1))
                    except (OSError,HTTPException):
                        raise ValueError("La descarga se interrumpió.") from None
                    if not block:
                        break
                    count+=len(block)
                    if count>release.asset_size:
                        raise ValueError("El instalador supera el tamaño esperado.")
                    digest.update(block)
                    output.write(block)
                    notify(progress,"Descargando instalador oficial",count,release.asset_size)
                if count!=release.asset_size or digest.hexdigest()!=release.asset_sha256:
                    raise ValueError("Tamaño o SHA-256 del instalador incorrecto.")
                output.flush()
                os.fsync(output.fileno())
            return
    raise ValueError("Demasiadas redirecciones de descarga.")
