"""Deliver original art as a native ShiftMe archive and a local six-phase viewer.

No network requests, product profile access, placeholder art, or automatic
wallpaper activation. The normal application importer remains authoritative.
"""
from dataclasses import replace
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import tempfile

from shiftme.core import PHASES, PHASE_LABELS, Schedule, Settings, save_settings
from shiftme.library import create_theme, safe_name
from shiftme.recovery import export_selected, verify_bundle


def portable_archive(destination, name, images, *, schedule=None):
    """Use the actual product's exporter and verify all originals on readback."""
    name = safe_name(name)
    if set(images) != set(PHASES):
        raise ValueError("A portable world requires all six original phases")
    if schedule is None:
        schedule = Schedule()
    if not isinstance(schedule, Schedule):
        raise ValueError("Invalid six-phase schedule")
    destination = Path(destination)
    if destination.suffix.lower() != ".shiftme":
        raise ValueError("A portable world uses the .shiftme extension")
    # Never call data_root() or open the user's real ShiftMe profile.
    with tempfile.TemporaryDirectory(prefix="shiftme-authoring-") as directory:
        profile = Path(directory)
        ident = create_theme(profile, name, images)
        settings = Settings(schedule, ident, False, "system")
        save_settings(profile, settings, expected=Settings(), validate_theme=True)
        export_selected(profile, settings, destination)
    actual, actual_name, actual_images = verify_bundle(destination)
    if (actual != settings or actual_name != name
            or actual_images != images or actual.automatic):
        raise ValueError("Portable archive failed exact original readback")
    return destination


STYLE = """
:root{color-scheme:dark;font-family:Segoe UI,system-ui,sans-serif;background:#10131c;color:#e9edf7}
*{box-sizing:border-box}
body{margin:0;padding:clamp(12px,3vw,36px);max-width:1600px;margin-inline:auto}
h1{font-size:clamp(1.4rem,3vw,2.2rem);margin:.25rem 0}
p{color:#b6c0d4;line-height:1.5}
.stage{position:relative;width:100%;aspect-ratio:16/9;background:#090b12;overflow:hidden;border:1px solid #39415a;border-radius:14px}
.stage img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
#comparison{clip-path:inset(0 50% 0 0);display:none}
#divider{position:absolute;inset:0 auto 0 50%;width:2px;background:white;display:none;pointer-events:none}
.controls{display:flex;flex-wrap:wrap;align-items:center;gap:9px;margin:14px 0}
button,select,input{font:inherit}
button,select{color:inherit;background:#202838;border:1px solid #465574;border-radius:8px;padding:10px 14px;cursor:pointer}
button[aria-pressed=true]{background:#b1c7ff;color:#15213d;border-color:#b1c7ff;font-weight:700}
button:focus-visible,select:focus-visible,input:focus-visible{outline:3px solid #b1c7ff}
input[type=range]{accent-color:#b1c7ff;max-width:220px}
small{display:block;color:#b6c0d4;overflow-wrap:anywhere;margin:6px 0}
@media(max-width:600px){button,select{padding:8px;font-size:.9rem}}
"""

SCRIPT = """
const frames = JSON.parse(document.getElementById('frames').textContent);
let current=0, comparing=false, timer=null;
const first=document.getElementById('primary'), second=document.getElementById('comparison');
const divider=document.getElementById('divider'), split=document.getElementById('split');
const target=document.getElementById('target'), compare=document.getElementById('compare');
const play=document.getElementById('play'), phaseButtons=[...document.querySelectorAll('[data-phase]')];
function render(){
  const frame=frames[current], other=frames[Number(target.value)];
  first.src=frame.file; first.alt=frame.label;
  if(comparing){second.src=other.file;second.alt=other.label;}
  second.style.display=comparing?'block':'none';
  divider.style.display=comparing?'block':'none';
  second.style.clipPath='inset(0 '+(100-Number(split.value))+'% 0 0)';
  divider.style.left=split.value+'%';
  split.disabled=!comparing; target.disabled=!comparing;
  compare.setAttribute('aria-pressed',String(comparing));
  phaseButtons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===current)));
  document.getElementById('phase').textContent=frame.label+' · '+frame.dimensions.join(' × ');
  document.getElementById('hash').textContent='SHA-256: '+frame.sha256;
  document.getElementById('compareinfo').textContent=comparing?'Izquierda: '+other.label+' · derecha: '+frame.label:'';
}
function stop(){if(timer!==null){clearInterval(timer);timer=null;}play.textContent='Reproducir ciclo';play.setAttribute('aria-pressed','false');}
function move(i){current=(i+frames.length)%frames.length;render();}
phaseButtons.forEach((b,i)=>b.addEventListener('click',()=>{stop();move(i);}));
target.addEventListener('change',render);split.addEventListener('input',render);
compare.addEventListener('click',()=>{stop();comparing=!comparing;render();});
play.addEventListener('click',()=>{
 if(timer!==null){stop();return;}
 comparing=false;render();
 play.textContent='Pausar';play.setAttribute('aria-pressed','true');
 timer=setInterval(()=>move(current+1),1800);
});
document.addEventListener('keydown',e=>{
 if(['INPUT','SELECT','BUTTON'].includes(document.activeElement.tagName))return;
 if(e.key==='ArrowLeft'||e.key==='ArrowRight'){stop();move(current+(e.key==='ArrowRight'?1:-1));e.preventDefault();}
});
render();
"""


def review_html(manifest, *, prefix="originals/", production=False):
    """Preview original files at the same coordinates, never combine wallpapers."""
    # Prefix is supplied only by the two authoring call sites; reject traversal
    # or URL schemes even if a future caller passes an unchecked value.
    parts = prefix.rstrip("/").split("/")
    if (not prefix.endswith("/") or not all(
            p and p not in (".", "..") and all(c.isascii() and (c.isalnum() or c in "_-") for c in p)
            for p in parts)):
        raise ValueError("Unsafe relative review asset directory")
    if set(manifest["images"]) != set(PHASES):
        raise ValueError("Review requires six phases")
    frames = []
    for phase in PHASES:
        image = manifest["images"][phase]
        if image["file"] not in (phase+".png", phase+".jpg"):
            raise ValueError("Invalid phase filename")
        frames.append({"file": prefix+image["file"], "label": PHASE_LABELS[phase],
                       "dimensions": image["dimensions"], "sha256": image["sha256"]})
    # Only static keys/validated phase paths and image metadata are inserted.
    payload = json.dumps(frames, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    buttons = "".join('<button data-phase="%d" aria-pressed="false">%s</button>' % (i,escape(row["label"])) for i,row in enumerate(frames))
    options = "".join('<option value="%d"%s>%s</option>' % (i,' selected' if i==3 else '',escape(row["label"])) for i,row in enumerate(frames))
    title = escape(manifest["world"]+" / "+manifest["revision"])
    notice = ("Candidato preparado: la revisión visual no sustituye la aceptación del propietario."
              if production else "Borrador de arte: no es una colección oficial ni un fondo instalado.")
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | ShiftMe Living Worlds</title>
<style>{STYLE}</style></head>
<body><small>SHIFTME · LIVING WORLDS</small><h1>{title}</h1>
<p>{notice} Comprueba que la cámara, la geometría y los objetos permanentes coincidan.</p>
<div class="stage"><img id="primary" src="{escape(frames[0]['file'],quote=True)}" alt="{escape(frames[0]['label'])}"><img id="comparison" alt=""><div id="divider"></div></div>
<div class="controls" aria-label="Seis fases">{buttons}</div>
<div class="controls"><button id="play" aria-pressed="false">Reproducir ciclo</button><button id="compare" aria-pressed="false">Comparar encuadre</button>
<label>Segunda fase <select id="target" disabled>{options}</select></label>
<label>División <input id="split" type="range" min="0" max="100" value="50" disabled></label></div>
<strong id="phase" aria-live="polite"></strong><small id="compareinfo"></small><small id="hash"></small>
<p>Se muestran los originales separados, sin filtros, interpolación ni reescalado del archivo fuente. La reproducción es solo una vista previa; no modifica el escritorio.</p>
<script type="application/json" id="frames">{payload}</script><script>{SCRIPT}</script>
</body></html>
"""
