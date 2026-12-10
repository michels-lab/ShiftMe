"""Read-only local approved EULA and build-collected third-party notices."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path,PurePosixPath
import re
import sys
import tkinter as tk
from tkinter import ttk

# Exact owner-approved localized ShiftMe EULA v2.0 digests.
# The source regression binds these to the build approval receipt.
EULA_DIGESTS={
    "es":"f31dace867f98ae19e30e122de746363ead06ba645e16b93f9ac075b50d474fd",
    "en":"56e551fd2674f58ca9c5f2e966f7ba0bc1f60189a86250d24b78bb10a0f896f5",
}
MAX_DOCUMENT=2*1024*1024
MAX_NOTICES=128

@dataclass(frozen=True)
class LegalDocument:
    title:str
    root:Path
    relative:str
    digest:str

def package_root():
    return Path(sys.executable).parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[1]

def is_link(path):
    return path.is_symlink() or (hasattr(path,"is_junction") and path.is_junction())

def relative_parts(value):
    if not isinstance(value,str) or not value or len(value)>240 or "\\" in value or ":" in value:
        raise ValueError("Ruta de aviso inválida")
    p=PurePosixPath(value)
    if p.is_absolute() or p.as_posix()!=value or any(x in (".","..") for x in p.parts) or not p.parts:
        raise ValueError("Ruta de aviso inválida")
    if any(any(ord(c)<32 for c in part) for part in p.parts):
        raise ValueError("Ruta de aviso inválida")
    return p.parts

def bounded_read(root,relative):
    p=Path(root)
    if is_link(p):
        raise ValueError("Ubicación de documentos no válida")
    for part in relative_parts(relative):
        p=p/part
        if is_link(p):
            raise ValueError("Enlace no permitido en documentos legales")
    if not p.is_file():
        raise FileNotFoundError("Documento local no incluido")
    if p.stat().st_size>MAX_DOCUMENT:
        raise ValueError("Documento supera el límite de lectura")
    with p.open("rb") as stream:
        raw=stream.read(MAX_DOCUMENT+1)
    if len(raw)>MAX_DOCUMENT:
        raise ValueError("Documento supera el límite de lectura")
    return raw

def catalog(root=None):
    root=Path(root if root is not None else package_root())
    documents=[LegalDocument("ShiftMe EULA — Español",root,"LICENSE.es.txt",EULA_DIGESTS["es"]),
               LegalDocument("ShiftMe EULA — English",root,"LICENSE.en.txt",EULA_DIGESTS["en"])]
    notices=root/"third-party-notices"
    try:
        def unique(pairs):
            out={}
            for k,v in pairs:
                if k in out: raise ValueError("Entrada duplicada")
                out[k]=v
            return out
        inventory=json.loads(bounded_read(notices,"inventory.json").decode("utf-8"),object_pairs_hook=unique)
        rows=inventory["notices"]
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_NOTICES:
            raise ValueError("Inventario de avisos inválido")
        additions=[]
        seen=set()
        for row in rows:
            component,relative,digest=row["component"],row["file"],row["sha256"]
            if not isinstance(component,str) or not 1<=len(component)<=80 or any(ord(c)<32 for c in component):
                raise ValueError("Componente inválido")
            parts=relative_parts(relative)
            if len(parts)<2 or parts[0]!=component or relative.casefold() in seen or not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
                raise ValueError("Aviso inválido")
            seen.add(relative.casefold())
            additions.append(LegalDocument("Terceros — "+relative,notices,relative,digest))
        coverage=inventory.get("distribution_notice_coverage")
        gaps=0
        if coverage is not None:
            if not isinstance(coverage,list) or not 1<=len(coverage)<=MAX_NOTICES:
                raise ValueError("Cobertura de avisos inválida")
            covered=set()
            for row in coverage:
                name,files,state=row["name"],row["notice_files"],row["status"]
                if not isinstance(name,str) or name.casefold() in covered or not isinstance(files,list) or state not in ("collected","partial","missing"):
                    raise ValueError("Cobertura de avisos inválida")
                covered.add(name.casefold())
                if any(not isinstance(x,str) or x.casefold() not in seen or relative_parts(x)[0]!=name for x in files):
                    raise ValueError("Aviso de cobertura no vinculado")
                if (state=="missing" and files) or (state!="missing" and not files):
                    raise ValueError("Estado de cobertura inconsistente")
                gaps+=state!="collected"
        documents.extend(additions)
        status=f"{len(additions)} avisos recopilados en la compilación; no implica revisión de redistribución completa."
        if gaps:
            status+=f" {gaps} componente(s) con avisos faltantes o parciales."
    except FileNotFoundError:
        status="Avisos de terceros no incluidos en este paquete."
    except (OSError,ValueError,KeyError,TypeError,UnicodeError):
        status="Inventario de terceros no verificable; no se muestran avisos no vinculados."
    return documents,status

def document_text(document):
    raw=bounded_read(document.root,document.relative)
    if sha256(raw).hexdigest()!=document.digest:
        raise ValueError("El documento no coincide con su SHA-256 aprobado o registrado.")
    if not raw.strip():
        raise ValueError("Documento vacío")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Upstream notices may use a Windows legacy encoding; hashes always
        # describe the exact original bytes, not the rendered characters.
        return raw.decode("cp1252")

def open_viewer(parent,root=None):
    docs,status=catalog(root)
    win=tk.Toplevel(parent)
    win.title("Licencias y avisos de ShiftMe")
    win.configure(bg="#151b2c")
    win.transient(parent)
    win.geometry("680x500")
    win.minsize(450,320)
    panel=ttk.Frame(win,padding=12)
    panel.pack(fill="both",expand=True)
    ttk.Label(panel,text="Documentos locales · solo lectura",font=("Segoe UI",12,"bold")).pack(anchor="w")
    ttk.Label(panel,text=status,wraplength=620).pack(anchor="w",pady=(3,6))
    choice=ttk.Combobox(panel,state="readonly",values=[d.title for d in docs])
    choice.pack(fill="x")
    content=ttk.Frame(panel)
    content.pack(fill="both",expand=True,pady=6)
    text=tk.Text(content,wrap="word",bg="#222b40",fg="#eef0f7",insertbackground="#eef0f7",
                 relief="flat",padx=10,pady=8,font=("Segoe UI",10),takefocus=True)
    scroll=ttk.Scrollbar(content,orient="vertical",command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right",fill="y")
    text.pack(side="left",fill="both",expand=True)
    result=ttk.Label(panel,wraplength=620)
    result.pack(anchor="w")
    ttk.Button(panel,text="Cerrar",command=win.destroy).pack(anchor="e",pady=(4,0))
    def render(_=None):
        document=docs[choice.current()]
        try:
            body=document_text(document)
            result.configure(text="SHA-256 verificado: "+document.digest)
        except (OSError,ValueError,UnicodeError):
            body="Documento local no disponible o no verificable. No se sustituye por otro texto."
            result.configure(text="Sin verificación")
        text.configure(state="normal")
        text.delete("1.0","end")
        text.insert("1.0",body)
        text.configure(state="disabled")
        text.yview_moveto(0)
    choice.bind("<<ComboboxSelected>>",render)
    choice.current(0)
    render()
    # Explicit widget references also permit source UI acceptance without
    # screen-coordinate assumptions.
    win.document_choice=choice
    win.document_text=text
    win.document_status=result
    return win
