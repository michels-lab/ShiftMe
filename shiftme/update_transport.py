"""Shared fail-closed HTTP envelope for anonymous ShiftMe update traffic."""
from dataclasses import dataclass
from http.client import HTTPException
from time import monotonic
from urllib.error import URLError


class UpdateTimeout(ValueError):
    """The update operation exceeded its monotonic time budget."""


@dataclass(frozen=True)
class Deadline:
    end: float
    clock: object = monotonic

    @classmethod
    def start(cls, seconds, clock=monotonic):
        return cls(clock()+seconds, clock)

    def check(self):
        if self.clock() >= self.end:
            raise UpdateTimeout("Se agotó el tiempo de la consulta o descarga.")

    def timeout(self, maximum=8):
        remaining=self.end-self.clock()
        if remaining<=0:
            raise UpdateTimeout("Se agotó el tiempo de la consulta o descarga.")
        return min(maximum, remaining)


def response_length(response, url, maximum, *, expected=None):
    """Require the requested origin, success status and unambiguous framing."""
    if response.geturl()!=url or response.status!=200:
        raise ValueError("Respuesta de actualización inesperada.")
    headers=response.headers
    encodings=headers.get_all("Content-Encoding",[])
    if encodings and encodings!=["identity"]:
        raise ValueError("Codificación de actualización inesperada.")
    lengths=headers.get_all("Content-Length",[])
    transfer=headers.get_all("Transfer-Encoding",[])
    if transfer and (transfer!=["chunked"] or lengths):
        raise ValueError("Encuadre de actualización ambiguo.")
    if not lengths:
        return None
    if len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0])>12:
        raise ValueError("Tamaño anunciado de actualización inválido.")
    length=int(lengths[0])
    if not 0<=length<=maximum or (expected is not None and length!=expected):
        raise ValueError("Tamaño anunciado de actualización incorrecto.")
    return length


def read_block(response, size, deadline):
    """Read at most one buffered network block and reject late EOF as well."""
    deadline.check()
    try:
        result=getattr(response,"read1",response.read)(size)
    except (OSError, HTTPException, URLError) as exc:
        raise ValueError("La consulta o descarga se interrumpió.") from None
    deadline.check()
    if not isinstance(result, bytes) or len(result)>size:
        raise ValueError("Respuesta de actualización fuera del límite.")
    return result


def read_metadata(response, url, maximum, deadline):
    declared=response_length(response,url,maximum)
    data=bytearray()
    while True:
        chunk=read_block(response,min(64*1024,maximum-len(data)+1),deadline)
        if not chunk:
            break
        data.extend(chunk)
        if len(data)>maximum:
            raise ValueError("Respuesta de actualización demasiado grande.")
        if declared is not None and len(data)>declared:
            raise ValueError("Tamaño de respuesta inconsistente.")
    if declared is not None and len(data)!=declared:
        raise ValueError("Respuesta de actualización incompleta.")
    return bytes(data)
