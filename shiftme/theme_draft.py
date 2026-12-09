"""An in-memory, exact-byte theme draft. No profile writes until explicit commit."""
from dataclasses import dataclass
from pathlib import Path
from .art import preview_ppm,scene
from .core import PHASES,bmp_info
from .library import normalize,read_bounded,safe_name,create_theme,originals,recoverable_originals
from .locking import exclusive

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
    def replace(self,phase,data,label):
        if phase not in PHASES or not isinstance(data,bytes):
            raise ValueError("Fase o imagen inválida")
        bmp=normalize(data)
        w,h,*_=bmp_info(bmp)
        # Store only original bytes plus a small preview, not full duplicate BMPs.
        item=PhaseImage(data,preview_ppm(bmp,180,101),(w,h),str(label))
        self.images[phase]=item
        return item
    def choose(self,phase,path):
        path=Path(path)
        if not path.is_file():
            raise ValueError("Selecciona un archivo de imagen")
        return self.replace(phase,read_bounded(path),path.name)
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
