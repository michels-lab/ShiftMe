"""Deterministic schedule, durable preferences, theme validation."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import json
import os
import re
import shutil
import struct
import tempfile
import uuid

LEGACY_PHASES = ("dawn", "day", "dusk", "night")
PHASES = ("midnight", "dawn", "day", "noon", "dusk", "night")
PHASE_LABELS = dict(zip(PHASES, ("Madrugada", "Amanecer", "Mañana", "Mediodía", "Tarde", "Noche")))
DEFAULT_TIMES = ("00:00", "06:00", "09:00", "12:00", "17:00", "20:00")
NEW_PHASES = ("midnight", "noon")


def phase_set(keys, *, legacy=False):
    """Return canonical ordered IDs; reject partial or ambiguous collections."""
    keys=set(keys)
    if keys==set(PHASES):
        return PHASES
    if legacy and keys==set(LEGACY_PHASES):
        return LEGACY_PHASES
    raise ValueError("Expected exactly six images (or an explicitly historical four-image package)")

MAX_IMAGE = 64 * 1024 * 1024

def minutes(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        raise ValueError("Use HH:MM (00:00–23:59)")
    h, m = map(int, value.split(":"))
    return h * 60 + m

@dataclass(frozen=True)
class Schedule:
    times: tuple = DEFAULT_TIMES

    def __post_init__(self):
        if len(self.times) != len(PHASES):
            raise ValueError("Exactly six phase start times are required")
        points = tuple(map(minutes, self.times))
        if any(a >= b for a, b in zip(points, points[1:])):
            raise ValueError("Phase start times must be strictly increasing")
        object.__setattr__(self, "times", tuple(self.times))

    @classmethod
    def migrate_legacy(cls, times):
        """Preserve four historical boundaries when two new slots fit; otherwise propose defaults.
        Historical settings are always paused on read and original bytes are not rewritten.
        """
        if len(times)!=len(LEGACY_PHASES):
            raise ValueError("Invalid historical schedule")
        dawn,day,dusk,night=map(minutes,times)
        if not dawn<day<dusk<night:
            raise ValueError("Invalid historical phase order")
        if dawn==0 or dusk-day<2:
            return cls()
        noon=720 if day<720<dusk else (day+dusk)//2
        return cls(("00:00",times[0],times[1],f"{noon//60:02}:{noon%60:02}",times[2],times[3]))

    def phase(self, moment):
        now = moment.hour * 60 + moment.minute
        for phase, start in reversed(tuple(zip(PHASES, self.times))):
            if now >= minutes(start):
                return phase
        return "night"

    def next_transition(self, moment):
        """Next strictly future phase and minutes until its boundary (local clock)."""
        point=moment.hour*60+moment.minute
        for phase,start in zip(PHASES,self.times):
            delta=minutes(start)-point
            if delta>0:
                return phase,start,delta
        return PHASES[0],self.times[0],1440-point+minutes(self.times[0])

@dataclass(frozen=True)
class Settings:
    schedule: Schedule = Schedule()
    theme: str = "horizon"
    automatic: bool = False
    display_mode: str = "system"

    def __post_init__(self):
        if not isinstance(self.schedule, Schedule):
            raise ValueError("Invalid schedule")
        if self.theme != "horizon" and not (isinstance(self.theme, str) and re.fullmatch(r"[0-9a-f]{32}", self.theme)):
            raise ValueError("Invalid theme ID")
        if type(self.automatic) is not bool:
            raise ValueError("Invalid automatic setting")
        if self.display_mode not in ("system", "fit", "fill", "fit_all", "fill_all"):
            raise ValueError("Invalid display mode")

    def encode(self):
        return {"schema": 3, "times": list(self.schedule.times), "theme": self.theme, "automatic": self.automatic, "display_mode": self.display_mode}

    @classmethod
    def decode(cls, obj):
        if not isinstance(obj, dict) or type(obj.get("schema")) is not int or obj["schema"] not in (1, 2, 3):
            raise ValueError("Unsupported settings schema")
        if not isinstance(obj.get("times"), list):
            raise ValueError("Invalid times")
        if type(obj.get("automatic")) is not bool:
            raise ValueError("Invalid automatic setting")
        historical=obj["schema"] in (1,2)
        schedule=Schedule.migrate_legacy(tuple(obj["times"])) if historical else Schedule(tuple(obj["times"]))
        return cls(schedule, obj["theme"], False if historical else obj["automatic"],
                   "system" if obj["schema"] == 1 else obj["display_mode"])

def data_root():
    if os.name == "nt":
        root = os.environ.get("LOCALAPPDATA")
        if not root:
            raise RuntimeError("LocalAppData is not available")
        return Path(root) / "ShiftMe"
    raise RuntimeError("ShiftMe desktop is currently Windows-only")

def atomic_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".shiftme-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def read_settings(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Unsafe settings link")
    if path.stat().st_size > 65536:
        raise ValueError("Settings file too large")
    return Settings.decode(json.loads(path.read_text(encoding="utf-8")))

def load_settings(root):
    p = Path(root) / "settings.json"
    if p.is_symlink():
        raise ValueError("Unsafe primary settings link")
    if p.exists():
        return read_settings(p)
    if any(p.with_suffix(s).exists() or p.with_suffix(s).is_symlink() for s in (".backup1.json", ".backup2.json")):
        raise ValueError("Primary settings missing; recovery required. Backups preserved.")
    return Settings()

def save_settings(root, settings, expected=None, *, validate_theme=False, write=True):
    """One profile transaction: compare, validate, publish and confirm under the lock.

    A safety pause deliberately does not validate the active collection:
    damaged images must never prevent disabling automation.
    """
    from .locking import exclusive
    with exclusive(Path(root)/"settings.lock"):
        current=load_settings(root)
        if expected is not None and current!=expected:
            raise ValueError("Settings changed in another process; reopen ShiftMe")
        if validate_theme:
            from .library import require_complete
            require_complete(root,settings.theme)
        if not write and settings!=current:
            raise ValueError("Read-only profile validation cannot change settings")
        if write:
            _save_settings(root, settings)
        if load_settings(root)!=settings:
            raise OSError("Settings publication could not be confirmed")
        return settings

def _save_settings(root, settings):
    p = Path(root) / "settings.json"
    load_settings(root)  # Refuse to reset missing/corrupt primary when recovery exists.
    if p.exists():
        read_settings(p)  # Never overwrite an unknown or corrupt primary.
        previous = p.read_bytes()
        b1, b2 = p.with_suffix(".backup1.json"), p.with_suffix(".backup2.json")
        if b1.is_symlink() or b2.is_symlink():
            raise ValueError("Unsafe backup link")
        if b1.exists():
            try:
                read_settings(b1)
            except (ValueError,KeyError,TypeError):
                # Archive damaged generation before replacing it. Preserve b2,
                # which may be the last valid historical backup.
                if b1.stat().st_size>65536:
                    raise ValueError("Oversized backup; manual recovery required")
                atomic_bytes(p.parent/"recovery"/(uuid.uuid4().hex+".json"),b1.read_bytes())
            else:
                if b2.exists():
                    try:
                        read_settings(b2)
                    except (ValueError,KeyError,TypeError):
                        if b2.stat().st_size>65536:
                            raise ValueError("Oversized backup; manual recovery required")
                        atomic_bytes(p.parent/"recovery"/(uuid.uuid4().hex+".json"),b2.read_bytes())
                atomic_bytes(b2,b1.read_bytes())
        atomic_bytes(b1, previous)
    atomic_bytes(p, (json.dumps(settings.encode(), indent=2) + "\n").encode("utf-8"))

def bmp_header_info(header,length):
    if len(header) < 54 or length < 54 or length > MAX_IMAGE or header[:2] != b"BM":
        raise ValueError("Expected a bounded BMP file")
    total, _, _, offset = struct.unpack_from("<IHHI", header, 2)
    dib, w, h, planes, bits, compression = struct.unpack_from("<IiiHHI", header, 14)
    if dib != 40 or offset < 54 or total != length or not (1 <= w <= 8192 and 1 <= h <= 8192) or planes != 1 or bits != 24 or compression != 0:
        raise ValueError("Only bottom-up uncompressed 24-bit BMP images are supported")
    stride = (w * 3 + 3) & ~3
    if offset + stride * h > length:
        raise ValueError("Truncated BMP pixels")
    return w, h, offset, stride


def bmp_info(data):
    return bmp_header_info(data[:54],len(data))

def read_bmp(path):
    with Path(path).open("rb") as handle:
        data = handle.read(MAX_IMAGE + 1)
    bmp_info(data)
    return data

def import_theme(root, sources, name="Tema personalizado"):
    from .library import import_files
    return import_files(root,name,sources)

def theme_path(root, theme, phase):
    from .library import image_path
    return image_path(root,theme,phase)

class Controller:
    """Only record a phase as applied after the platform adapter succeeds."""
    def __init__(self, adapter, resolve):
        self.adapter = adapter
        self.resolve = resolve
        self.last = None

    def tick(self, settings, now=None, force=False):
        if not settings.automatic and not force:
            self.last = None  # Re-enabling reconciles the current phase.
            return False
        phase = settings.schedule.phase(now or datetime.now())
        key = (settings.theme, phase)
        if not force and key == self.last:
            return False
        self.adapter(self.resolve(*key))
        self.last = key
        return True
