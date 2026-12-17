"""Native Windows trust and PE version APIs. No external command or executable launch."""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import os
from pathlib import Path
import uuid

# WINTRUST_ACTION_GENERIC_VERIFY_V2; the actual trusted signer is retrieved
# from the provider state, not from an independently parsed certificate list.
ACTION=uuid.UUID("00aac56b-cd44-11d0-8cc2-00c04fc295ee")
WTD_UI_NONE=2
WTD_REVOKE_WHOLECHAIN=1
WTD_CHOICE_FILE=1
WTD_STATEACTION_VERIFY=1
WTD_STATEACTION_CLOSE=2
WTD_REVOCATION_CHECK_CHAIN_EXCLUDE_ROOT=0x80
WTD_CACHE_ONLY_URL_RETRIEVAL=0x1000
WTD_DISABLE_MD2_MD4=0x2000

class FileInfo(c.Structure):
    _fields_=[("cbStruct",w.DWORD),("pcwszFilePath",w.LPCWSTR),
              ("hFile",w.HANDLE),("pgKnownSubject",c.c_void_p)]

class TrustData(c.Structure):
    _fields_=[("cbStruct",w.DWORD),("pPolicyCallbackData",c.c_void_p),
              ("pSIPClientData",c.c_void_p),("dwUIChoice",w.DWORD),
              ("fdwRevocationChecks",w.DWORD),("dwUnionChoice",w.DWORD),
              ("pFile",c.POINTER(FileInfo)),("dwStateAction",w.DWORD),
              ("hWVTStateData",w.HANDLE),("pwszURLReference",w.LPCWSTR),
              ("dwProvFlags",w.DWORD),("dwUIContext",w.DWORD),
              ("pSignatureSettings",c.c_void_p)]

class CertContext(c.Structure):
    _fields_=[("dwCertEncodingType",w.DWORD),("pbCertEncoded",c.c_void_p),
              ("cbCertEncoded",w.DWORD),("pCertInfo",c.c_void_p),("hCertStore",w.HANDLE)]

class ProviderCertPrefix(c.Structure):
    # Only the first two documented fields are dereferenced.
    _fields_=[("cbStruct",w.DWORD),("pCert",c.POINTER(CertContext))]

def require_windows():
    if os.name!="nt":
        raise ValueError("Windows native installer verification required")

def dll(name):
    require_windows()
    return c.WinDLL(name,use_last_error=True,winmode=0x800) # LOAD_LIBRARY_SEARCH_SYSTEM32

def bind(lib,name,args,result):
    fn=getattr(lib,name)
    fn.argtypes=args
    fn.restype=result
    return fn

def authenticode(path):
    """Validate the OS trust policy, then hash the exact verified leaf DER."""
    require_windows()
    path=str(Path(path).resolve(strict=True))
    lib=dll("wintrust.dll")
    verify=bind(lib,"WinVerifyTrust",(w.HWND,c.c_void_p,c.POINTER(TrustData)),w.LONG)
    provider=bind(lib,"WTHelperProvDataFromStateData",(w.HANDLE,),c.c_void_p)
    signer=bind(lib,"WTHelperGetProvSignerFromChain",(c.c_void_p,w.DWORD,w.BOOL,w.DWORD),c.c_void_p)
    certificate=bind(lib,"WTHelperGetProvCertFromChain",(c.c_void_p,w.DWORD),c.POINTER(ProviderCertPrefix))
    action=(c.c_ubyte*16).from_buffer_copy(ACTION.bytes_le)
    fi=FileInfo(c.sizeof(FileInfo),path,None,None)
    td=TrustData()
    td.cbStruct=c.sizeof(td)
    td.dwUIChoice=WTD_UI_NONE
    td.fdwRevocationChecks=WTD_REVOKE_WHOLECHAIN
    td.dwUnionChoice=WTD_CHOICE_FILE
    td.pFile=c.pointer(fi)
    td.dwStateAction=WTD_STATEACTION_VERIFY
    # No network retrieval. If cached revocation evidence is insufficient,
    # fail closed rather than silently disabling revocation checks.
    td.dwProvFlags=WTD_REVOCATION_CHECK_CHAIN_EXCLUDE_ROOT|WTD_CACHE_ONLY_URL_RETRIEVAL|WTD_DISABLE_MD2_MD4
    td.dwUIContext=1
    try:
        status=verify(w.HWND(-1),c.byref(action),c.byref(td))
        if status!=0:
            raise ValueError(f"Windows Authenticode trust failed: 0x{status & 0xffffffff:08x}")
        if not td.hWVTStateData:
            raise ValueError("Missing verified trust state")
        data=provider(td.hWVTStateData)
        verified=signer(data,0,False,0) if data else None
        leaf=certificate(verified,0) if verified else None
        if not leaf or leaf.contents.cbStruct<c.sizeof(ProviderCertPrefix) or not leaf.contents.pCert:
            raise ValueError("Missing verified signer certificate")
        cert=leaf.contents.pCert.contents
        if not cert.pbCertEncoded or not 0<cert.cbCertEncoded<=1024*1024:
            raise ValueError("Invalid verified certificate size")
        return hashlib.sha256(c.string_at(cert.pbCertEncoded,cert.cbCertEncoded)).hexdigest()
    finally:
        td.dwStateAction=WTD_STATEACTION_CLOSE
        verify(w.HWND(-1),c.byref(action),c.byref(td))

class FixedInfo(c.Structure):
    _fields_=[(name,w.DWORD) for name in ("signature","structVersion","fileMS","fileLS",
        "productMS","productLS","flagsMask","flags","os","type","subtype","dateMS","dateLS")]

def product_name(chars):
    """Inno Setup pads the fixed-width resource with ASCII spaces."""
    name,sep,tail=chars.partition("\x00")
    if sep and tail.strip("\x00"):
        raise ValueError("Invalid trailing product-name data")
    return name.rstrip(" ")

def fixed_version_identity(info):
    """Require both numeric PE versions to describe exactly the same image."""
    if info.signature!=0xfeef04bd:
        raise ValueError("Invalid fixed file version")
    if (info.fileMS,info.fileLS)!=(info.productMS,info.productLS):
        raise ValueError("Conflicting installer file and product versions")
    return ".".join(str(v) for v in (info.fileMS>>16,info.fileMS&0xffff,info.fileLS>>16,info.fileLS&0xffff))

def installer_identity(path):
    """Read the fixed numeric file version and all declared product strings."""
    require_windows()
    path=str(Path(path).resolve(strict=True))
    lib=dll("version.dll")
    size=bind(lib,"GetFileVersionInfoSizeW",(w.LPCWSTR,c.POINTER(w.DWORD)),w.DWORD)
    read=bind(lib,"GetFileVersionInfoW",(w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p),w.BOOL)
    query=bind(lib,"VerQueryValueW",(c.c_void_p,w.LPCWSTR,c.POINTER(c.c_void_p),c.POINTER(w.UINT)),w.BOOL)
    unused=w.DWORD()
    n=size(path,c.byref(unused))
    if not 0<n<=1024*1024:
        raise ValueError("Missing or oversized installer version resource")
    buf=c.create_string_buffer(n)
    if not read(path,0,n,buf):
        raise ValueError("Cannot read installer version resource")
    def lookup(key,unit=1):
        value=c.c_void_p()
        length=w.UINT()
        if not query(buf,key,c.byref(value),c.byref(length)) or not value.value or not length.value:
            raise ValueError("Missing installer version field: "+key)
        start=c.addressof(buf)
        if not start<=value.value or value.value+length.value*unit>start+n:
            raise ValueError("Installer version resource bounds")
        return value.value,length.value
    p,count=lookup("\\")
    if count<c.sizeof(FixedInfo):
        raise ValueError("Incomplete fixed file version")
    info=FixedInfo.from_address(p)
    version=fixed_version_identity(info)
    p,count=lookup("\\VarFileInfo\\Translation")
    if count%4 or count>256:
        raise ValueError("Invalid version translation table")
    words=(c.c_ushort*(count//2)).from_address(p)
    names=set()
    for i in range(0,len(words),2):
        key=f"\\StringFileInfo\\{words[i]:04x}{words[i+1]:04x}\\ProductName"
        p,count=lookup(key,2)
        if count>256:
            raise ValueError("Oversized product name")
        names.add(product_name(c.wstring_at(p,count)))
    if len(names)!=1:
        raise ValueError("Ambiguous installer product identity")
    return names.pop(),version
