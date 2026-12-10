"""One strict, bounded, cancellable byte reader for portable ZIP contracts."""
import hashlib
import json
import os
import re
import zipfile

CHUNK=1024*1024
SHA256=re.compile(r"[0-9a-f]{64}\Z")

def valid_digest(value):
    return isinstance(value,str) and SHA256.fullmatch(value) is not None

def strict_json(data):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:
                raise ValueError("Duplicate archive metadata field: "+key)
            result[key]=value
        return result
    def reject(value):
        raise ValueError("Invalid archive metadata constant: "+value)
    try:
        return json.loads(data,object_pairs_hook=unique,parse_constant=reject)
    except RecursionError as exc:
        raise ValueError("Archive metadata nesting exceeds limit") from exc

def entries(z,*,max_entries,max_total,entry_limit):
    """Check complete central-directory contract before opening a payload."""
    infos=z.infolist()
    if not 1<=len(infos)<=max_entries:
        raise ValueError("Invalid archive entry count")
    by={}
    total=0
    for info in infos:
        if info.filename in by or info.orig_filename!=info.filename:
            raise ValueError("Unexpected or duplicate archive entries")
        if (info.is_dir() or info.flag_bits&1 or
                info.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) or
                not 1<=info.file_size<=entry_limit(info.filename)):
            raise ValueError("Invalid archive entry size or format")
        total+=info.file_size
        if total>max_total:
            raise ValueError("Archive exceeds total byte limit")
        by[info.filename]=info
    if "manifest.json" not in by:
        raise ValueError("Archive manifest missing")
    return by

def read_entry(z,name,limit,*,expected=None,checkpoint=None):
    """Read exact declared bytes, with SHA-256 and chunk cancellation checkpoints."""
    info=z.getinfo(name)
    if not 1<=info.file_size<=limit:
        raise ValueError("Archive entry exceeds limit")
    if expected is not None and not valid_digest(expected):
        raise ValueError("Invalid image digest")
    sha=hashlib.sha256()
    result=bytearray()
    with z.open(info,"r") as stream:
        if checkpoint is not None:
            checkpoint(0,info.file_size)
        while chunk:=stream.read(min(CHUNK,limit+1-len(result))):
            result.extend(chunk)
            if len(result)>limit or len(result)>info.file_size:
                raise ValueError("Archive entry exceeded declared bounds")
            sha.update(chunk)
            if checkpoint is not None:
                checkpoint(len(result),info.file_size)
    if len(result)!=info.file_size:
        raise ValueError("Archive entry length mismatch")
    if expected is not None and sha.hexdigest()!=expected:
        raise ValueError("Collection image digest mismatch")
    return bytes(result)

def exact_digest(handle,limit,on_progress=None):
    """Hash complete file bytes, then rewind for exact payload validation."""
    handle.seek(0,os.SEEK_END)
    size=handle.tell()
    if not 1<=size<=limit:
        raise ValueError("Archive exceeds file limit")
    if on_progress is not None:
        on_progress(0,size)
    handle.seek(0)
    sha=hashlib.sha256()
    total=0
    while chunk:=handle.read(CHUNK):
        total+=len(chunk)
        if total>limit or total>size:
            raise ValueError("Archive changed during hashing")
        sha.update(chunk)
        if on_progress is not None:
            on_progress(total,size)
    if total!=size:
        raise ValueError("Archive changed during hashing")
    handle.seek(0)
    return sha.hexdigest()
