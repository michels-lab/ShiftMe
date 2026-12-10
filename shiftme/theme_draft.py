"""An in-memory, exact-byte theme draft. No profile writes until explicit commit."""
from dataclasses import dataclass
from pathlib import Path
from .art import preview_ppm,scene
from .core import PHASES,bmp_info
from .library import normalize,read_bounded,safe_name,create_theme,originals,recoverable_originals
from .locking import exclusive
from .archive_publish import notify

@dataclass(frozen=True)
class PhaseImage:
    data: bytes
    thumbnail: bytes
    dimensions: tuple
    label: str

class ThemeDraft:
    def __init__(self,name=""):
        self.name=name
        self.images={}
    @classmethod
    def duplicate(cls,root,ident):
        if ident=="horizon":
            name="Horizon"
            images={p:scene(p) for p in PHASES}
        else:
            name,images=originals(root,ident)
        return cls.from_images(name[:72]+" — copia",images)
    @classmethod
    def recover(cls,root,ident):
        name,images=recoverable_originals(root,ident)
        return cls.from_images(name[:64]+" — recuperada",images)
    @classmethod
    def from_images(cls,name,images):
        draft=cls(name)
        for phase in PHASES:
            if phase in images:
                draft.replace(phase,images[phase],"Original de colección")
        return draft
    @staticmethod
    def validated(phase,data,label):
        if phase not in PHASES or not isinstance(data,bytes):
            raise ValueError("Fase o imagen inválida")
        bmp=normalize(data)
        w,h,*_=bmp_info(bmp)
        # Store only original bytes plus a small preview, not full duplicate BMPs.
        return PhaseImage(data,preview_ppm(bmp,180,101),(w,h),str(label))
    def replace(self,phase,data,label):
        item=self.validated(phase,data,label)
        self.images[phase]=item
        return item
    def choose(self,phase,path):
        path=Path(path)
        if not path.is_file():
            raise ValueError("Selecciona un archivo de imagen")
        return self.replace(phase,read_bounded(path),path.name)
    @classmethod
    def read_batch(cls,assignment,progress=None):
        """Read into a detached set; no partial draft changes on failure."""
        if not isinstance(assignment,dict) or not assignment or not set(assignment)<=set(PHASES):
            raise ValueError("Asignación de fases inválida")
        paths={}
        for phase,path in assignment.items():
            p=Path(path)
            if p.is_symlink() or not p.is_file():
                raise ValueError("Selecciona archivos de imagen válidos")
            paths[phase]=p.resolve(strict=True)
        if len(set(paths.values()))!=len(paths):
            raise ValueError("Selecciona un archivo distinto para cada fase")
        result={}
        for phase in PHASES:
            if phase not in paths:
                continue
            p=paths[phase]
            notify(progress,"Validando "+phase,len(result),len(paths))
            result[phase]=cls.validated(phase,read_bounded(p),p.name)
        notify(progress,"Imágenes validadas",len(result),len(paths))
        return result

    def apply_batch(self,items):
        if not isinstance(items,dict) or not items or not set(items)<=set(PHASES) or any(not isinstance(x,PhaseImage) for x in items.values()):
            raise ValueError("Imágenes no validadas")
        self.images={**self.images,**items}

    def swap(self,first,second):
        if first not in PHASES or second not in PHASES or first==second:
            raise ValueError("Selecciona dos fases diferentes")
        a,b=self.images.get(first),self.images.get(second)
        if a is None and b is None:
            raise ValueError("Ambas fases están vacías")
        for phase,item in ((first,b),(second,a)):
            if item is None:
                self.images.pop(phase,None)
            else:
                self.images[phase]=item

    def clear(self,phase):
        if phase not in PHASES:
            raise ValueError("Fase inválida")
        self.images.pop(phase,None)

    def ready(self):
        try:
            safe_name(self.name)
        except ValueError:
            return False
        return set(self.images)==set(PHASES)
    def commit(self,root):
        if not self.ready():
            raise ValueError("Nombre y seis imágenes requeridos")
        with exclusive(Path(root)/"settings.lock"):
            return create_theme(root,self.name,{p:self.images[p].data for p in PHASES})
