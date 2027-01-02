"""Exact-artifact personal Windows stable release, with explicit owner intent.

Production signing and independent redistribution review are not prerequisites
for the owner-authorized unsigned personal channel. No legal clearance is
asserted. The verified notices and complete installer checks remain mandatory.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from urllib.request import Request,urlopen

from shiftme import __version__
from shiftme.updates import SIGNER_SHA256,official_setup_name,REPO,MAX_INSTALLER
from tools.distribution_integrity import unique
from tools.workspace_pixels import workspace_painted
from PIL import Image

INTENT=Path("packaging/windows/release-intent.json")
SHA=re.compile("[0-9a-f]{40}")
HASH=re.compile("[0-9a-f]{64}")
REQUIRED_WORKFLOWS=("ShiftMe CI","Windows actual wallpaper readback",
                    "Windows packaged executable launch and capture","Windows actual cross-version upgrade")
REQUIRED_LIFECYCLE={"INSTALL_PASS","LAUNCH_PASS","REINSTALL_PASS","UNINSTALL_PASS",
                    "PROFILE_PRESERVED_PASS","OWNED_STARTUP_CLEANUP_PASS","INSTALLED_HOME_ABOUT_TWO_VIEWPORTS_PASS",
                    "INSTALLED_LIBRARY_TWO_VIEWPORTS_PASS","INSTALLED_SCHEDULE_TWO_VIEWPORTS_PASS"}
REQUIRED_UPGRADE={"BASELINE_INSTALLED","CANDIDATE_UPGRADE_INSTALLED","HISTORICAL_BYTES_PRESERVED",
                  "MIGRATED_SIX_BOUNDARIES_PAUSED","LEGACY_REQUIRES_COMPLETION","STARTUP_OPT_IN_PRESERVED",
                  "WALLPAPER_UNCHANGED","UPGRADED_UNINSTALL_PRESERVED"}

def require(condition,message):
    if not condition: raise ValueError(message)

def read_json(path):
    path=Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=32*1024*1024,"Invalid evidence file")
    return json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique)

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block:=stream.read(1024*1024): h.update(block)
    return h.hexdigest()

def intent(path=INTENT):
    value=read_json(path)
    required={"schema":"shiftme-personal-release-v1","repository":REPO,"version":__version__,
              "platform":"windows","channel":"github-stable","unsigned_personal_use":True,
              "independent_redistribution_review_gate":False,"retain_third_party_notices":True,
              "automatic_unsigned_install":False}
    require(set(value)==set(required)|{"owner_authorization"},"Unexpected release intent fields")
    for key,expected in required.items():
        require(type(value[key]) is type(expected) and value[key]==expected,"Invalid release intent: "+key)
    require(isinstance(value["owner_authorization"],str) and len(value["owner_authorization"])>=20,"Missing owner authorization")
    require(SIGNER_SHA256 is None,"Unsigned personal route must not replace a production signer")
    return value

def validate_visual_receipt(source,digest,visual):
    require(visual["source_commit"]==source and visual["artifact_sha256"]=={"desktop":digest},"Installed visual evidence from wrong artifact")
    screenshots=visual["screenshots"]
    # Keep the mandatory matrix exact. Startup is a distinct, transient
    # surface, not a replacement for either viewport of any workspace.
    required={(s,v) for s in ("home","about","schedule","library") for v in ("compact","wide")}
    startup=visual.get("splash_capture")
    require(startup in ("captured","missed-fast-startup"),"Missing explicit installed startup observation")
    expected=required|({("splash","installed")} if startup=="captured" else set())
    pairs=[(x["surface"],x["viewport"]) for x in screenshots]
    require(set(pairs)==expected and len(pairs)==len(expected),
            "Missing, duplicate or unexpected installed captures")
    require(all(x["candidate_artifact_sha256"]==digest
                and x["path"]==x["surface"]+"-"+x["viewport"]+".png"
                and HASH.fullmatch(x["sha256"]) for x in screenshots),
            "Installed capture source or filename mismatch")

def validate_receipts(source,setup,build,installed,wizard,upgrade,visual):
    require(SHA.fullmatch(source),"Exact source SHA required")
    require(0<Path(setup).stat().st_size<=MAX_INSTALLER,"Setup exceeds bounded official updater contract")
    digest=sha(setup)
    require(build["schema"]=="shiftme-setup-build-v1" and build["source_commit"]==source
            and build["version"]==__version__ and build["official_asset_name"]==official_setup_name(__version__)
            and build["setup_sha256"]==digest,"Setup source/version/digest mismatch")
    dist=build["distribution_integrity"]
    require(dist["status"]=="VERIFIED_EVIDENCE_ONLY_NOT_REDISTRIBUTION_CLEARANCE" and dist["notice_count"]>0
            and dist["native_summary"]["unresolved_imports"]==0 and dist["native_summary"]["ambiguous_imports"]==0,
            "Actual notices and resolved native inventory required")
    require(installed["source_commit"]==source and installed["setup_sha256"]==digest
            and REQUIRED_LIFECYCLE<=set(installed["checks"]),"Exact installed lifecycle missing")
    require(all(installed["distribution_integrity"].get(x)==dist for x in ("INSTALL","REINSTALL")),"Installed notices differ")
    require(installed.get("included_worlds")=={"INSTALL":19,"REINSTALL":19},
            "All 19 original collections must survive installation and reinstallation")
    selection=installed.get("included_world_selection",{})
    require(selection.get("included_collections")==19 and selection.get("originals_verified")==6
            and selection.get("settings_preserved") is True
            and selection.get("browser_read_only") is True
            and selection.get("browser_screenshot",{}).get("candidate_artifact_sha256")==digest
            and selection.get("screenshot",{}).get("candidate_artifact_sha256")==digest,
            "Actual installed gallery selection and original-byte evidence missing")
    require(wizard["setup_sha256"]==digest,"Wizard evidence from wrong Setup")
    for language in ("english","spanish"):
        rows=[x for x in wizard["results"] if x["language"]==language]
        require(len(rows)==2 and all(rows[0].get(k) is True for k in ("full_text_match","decline_blocked","accept_enables_next","cancel_no_copy"))
                and all(rows[1].get(k) is True for k in ("interactive_install","installed_launch","desktop_shortcut_verified","start_menu_shortcut_verified","taskbar_help_absent","taskbar_guide_absent","taskbar_instructions_did_not_open","uninstall")),"Localized wizard gate missing")
    require(upgrade["candidate"]==source and upgrade["new_setup_sha256"]==digest
            and upgrade["new_version"]==__version__ and REQUIRED_UPGRADE<=set(upgrade["checks"]),"Exact Setup upgrade evidence missing")
    validate_visual_receipt(source,digest,visual)
    return digest

def stage(source,out):
    owner=intent()
    setup=Path("dist/setup/ShiftMe-Setup.exe")
    build=read_json("dist/setup/setup-build.json")
    installed=read_json("installed-evidence/installed-lifecycle.json")
    wizard=read_json("wizard-evidence/wizard-evidence.json")
    upgrade=read_json("release-upgrade-evidence/upgrade-evidence.json")
    visual=read_json("installed-evidence/visual-evidence.json")
    digest=validate_receipts(source,setup,build,installed,wizard,upgrade,visual)
    for shot in [*visual["screenshots"],installed["included_world_selection"]["screenshot"],installed["included_world_selection"]["browser_screenshot"]]:
        name=shot["path"]
        path=Path("installed-evidence")/name
        require(Path(name).name==name and sha(path)==shot["sha256"],"Actual screenshot digest mismatch")
        if ((shot["surface"] in ("home","schedule","library","about") and shot["viewport"] in ("compact","wide"))
                or (shot["surface"]=="splash" and shot["viewport"]=="installed")):
            with Image.open(path) as actual:
                reason=workspace_painted(actual,shot["surface"])
            require(reason is None,"Installed screenshot has incomplete workspace paint: "+str(reason))
    out=Path(out); out.mkdir(exist_ok=False)
    name=official_setup_name(owner["version"])
    shutil.copyfile(setup,out/name)
    require(sha(out/name)==digest,"Release copy changed")
    (out/(name+".sha256")).write_text(digest+"  "+name+"\n",encoding="ascii")
    evidence={"schema":"shiftme-personal-release-evidence-v1","source_commit":source,"version":owner["version"],
              "artifact":name,"bytes":setup.stat().st_size,"sha256":digest,"signature":"unsigned",
              "license_sha256":build["license_sha256"],"third_party_notice_count":build["distribution_integrity"]["notice_count"],
              "distribution_evidence":"verified notices; no independent redistribution clearance asserted",
              "installed_checks":installed["checks"],"upgrade_checks":upgrade["checks"],
              "included_worlds":installed["included_worlds"],"included_world_selection":installed["included_world_selection"],
              "visual_capture_count":len(visual["screenshots"]),"splash_capture":visual["splash_capture"],"owner_review":"PENDING POST-RELEASE OWNER REVIEW"}
    (out/"release-evidence.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    (out/"release-notes.md").write_text(f"""# ShiftMe Windows v{owner['version']}

Nueva versión estable de Windows para uso personal. Los logos oficiales de
Michel’s Lab y ShiftMe se muestran lado a lado durante el inicio. La interfaz
prepara su geometría y primera vista con una ventana nativa opaca, sin
transición de transparencia en Windows. Ambiente utiliza controles ordinarios
sobre un contenedor opaco, no ventanas incrustadas en un Canvas. La pintura
queda a cargo de Tk/Windows; restaurar conserva la última vista reducida.
La colección
seleccionada prepara las demás fases en segundo plano, una por tarea y con
prioridad para la interacción. Vistas reducidas persistentes, lectura por
franjas de BMP grandes y reutilización de miniaturas sin modificar los
originales ni la calidad del wallpaper aplicado. La verificación de biblioteca
usa bloques de 1 MiB y los respaldos procesan un original a la vez. El respaldo
automático de inicio normal se ejecuta después de mostrar el dashboard.
Se conservan los espacios Ambiente, Programación y Biblioteca, las 19 colecciones
Living Worlds (114 imágenes originales), el explorador de seis fases,
la adaptación por pantalla, las colecciones personales y los respaldos verificados.
La latencia y memoria en el equipo de Michel siguen pendientes de revisión física.

**Instalador sin firma comercial.** Windows puede mostrar editor desconocido o
una advertencia de SmartScreen. Descarga manual; el actualizador nunca ejecuta
instaladores sin una identidad de firma aprobada. Comprueba el SHA-256 publicado.
Incluye la licencia bilingüe aprobada y los avisos de terceros; no se afirma
una aprobación independiente de redistribución. Android todavía no se distribuye.

Setup comprobado con instalación, arranque, reinstalación, desinstalación,
upgrade histórico, conservación de datos y capturas Ambiente/Programación/Biblioteca/Acerca de reales.
Revisión de Michel posterior a publicación.

Fuente exacta: {source}
""",encoding="utf-8")
    print("RELEASE_ARTIFACT_STAGED",name,digest,flush=True)

def command(*args):
    return subprocess.check_output(args,text=True).strip()

def api(endpoint):
    return json.loads(command("gh","api",endpoint))

def source_current(source):
    # File Steward may append only its own generated report after the merge.
    subprocess.run(["git","fetch","--no-tags","origin","main"],check=True)
    main=command("git","rev-parse","FETCH_HEAD")
    subprocess.run(["git","merge-base","--is-ancestor",source,main],check=True)
    changed=command("git","diff","--name-only",source,main).splitlines()
    require(all(x.startswith("reports/file-governance/") or x in {"docs/audits/FILE_GOVERNANCE_LOG.md","docs/WINDOWS_PACKAGING.md"} for x in changed),
            "Main advanced with changes outside generated File Steward reports")

def wait_workflows(source,seconds=1800):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        runs=api(f"repos/{REPO}/actions/runs?head_sha={source}&event=push&per_page=100")["workflow_runs"]
        selected={}
        for row in runs:
            if row["name"] in REQUIRED_WORKFLOWS and row["head_sha"]==source and row["head_branch"]=="main":
                selected.setdefault(row["name"],row)
        for name,row in selected.items():
            require(row["status"]!="completed" or row["conclusion"]=="success",f"Required workflow failed: {name}")
        if len(selected)==len(REQUIRED_WORKFLOWS) and all(x["status"]=="completed" and x["conclusion"]=="success" for x in selected.values()):
            return {name:row["id"] for name,row in selected.items()}
        time.sleep(20)
    raise ValueError("Required same-SHA workflows did not converge")

def public_release_metadata(tag):
    """Read release metadata; tolerate the shared runner's anonymous API quota.

    Authentication is used only for metadata on an explicit rate-limit response.
    The subsequent canonical public asset downloads remain unauthenticated.
    """
    from urllib.error import HTTPError
    endpoint=f"repos/{REPO}/releases/tags/{tag}"
    request=Request("https://api.github.com/"+endpoint,headers={
        "User-Agent":"ShiftMe-release-readback","Accept":"application/vnd.github+json"})
    for attempt in range(6):
        try:
            with urlopen(request,timeout=30) as response:
                return json.load(response)
        except HTTPError as exc:
            limited=exc.code==429 or (exc.code==403 and (
                exc.headers.get("X-RateLimit-Remaining")=="0" or exc.headers.get("Retry-After") is not None))
            if limited:
                print("PUBLIC_METADATA_RATE_LIMIT: authenticated metadata; anonymous asset verification still required",flush=True)
                return api(endpoint)
            if exc.code!=404 or attempt==5:
                raise
            time.sleep(5)

def publish(source,before,directory):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_EVENT_NAME")=="push"
            and os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_REPOSITORY")==REPO
            and os.environ.get("GITHUB_SHA")==source and SHA.fullmatch(source) and SHA.fullmatch(before),"Main push only")
    owner=intent()
    require(command("git","rev-parse","HEAD")==source,"Publisher checkout is not exact source")
    require(str(INTENT).replace("\\","/") in command("git","diff","--name-only",before,source).splitlines(),
            "No new explicit release intent in this main push")
    evidence=read_json(Path(directory)/"release-evidence.json")
    name=official_setup_name(owner["version"]); tag="v"+owner["version"]
    setup=Path(directory)/name; checksum=Path(directory)/(name+".sha256"); ev=Path(directory)/"release-evidence.json"
    require(evidence["source_commit"]==source and evidence["artifact"]==name and evidence["signature"]=="unsigned"
            and setup.stat().st_size==evidence["bytes"] and sha(setup)==evidence["sha256"]
            and checksum.read_text(encoding="ascii").split()==[evidence["sha256"],name],"Release artifact mismatch")
    require(api(f"repos/{REPO}")["private"] is False,"Expected official public source repository")
    require(not any(x.get("tag_name")==tag for x in api(f"repos/{REPO}/releases?per_page=100")),"Release version already exists")
    require(not command("git","ls-remote","--tags","origin","refs/tags/"+tag),"Release tag already exists")
    workflows=wait_workflows(source)
    source_current(source)
    evidence["exact_source_workflow_runs"]=workflows
    ev.write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    assets=[setup,checksum,ev]
    subprocess.run(["gh","release","create",tag,*map(str,assets),"--repo",REPO,"--target",source,
                    "--title","ShiftMe Windows "+tag,"--notes-file",str(Path(directory)/"release-notes.md"),
                    "--draft","--latest=false"],check=True)
    # Verify uploaded draft bytes before exposing the stable release.
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["gh","release","download",tag,"--repo",REPO,"--dir",tmp],check=True)
        require({p.name for p in Path(tmp).iterdir()}=={p.name for p in assets},"Draft asset inventory mismatch")
        require(all(sha(Path(tmp)/p.name)==sha(p) for p in assets),"Draft asset bytes mismatch")
    source_current(source)
    subprocess.run(["gh","release","edit",tag,"--repo",REPO,"--draft=false","--latest=true"],check=True)
    require(api(f"repos/{REPO}/commits/{tag}")["sha"]==source,"Published tag does not resolve to tested source")
    public=public_release_metadata(tag)
    require(public["tag_name"]==tag and public["draft"] is False and public["prerelease"] is False,"Public stable readback mismatch")
    by_name={x["name"]:x for x in public["assets"]}
    require(set(by_name)=={p.name for p in assets},"Public stable asset inventory mismatch")
    for p in assets:
        row=by_name[p.name]
        require(row["size"]==p.stat().st_size and row["digest"]=="sha256:"+sha(p),"Public asset metadata mismatch")
        public_url=f"https://github.com/{REPO}/releases/download/{tag}/{p.name}"
        require(row["browser_download_url"]==public_url,"Public download URL mismatch")
        h=hashlib.sha256(); count=0
        with urlopen(Request(public_url,headers={"User-Agent":"ShiftMe-release-readback"}),timeout=30) as stream:
            while block:=stream.read(1024*1024):
                count+=len(block);h.update(block)
                require(count<=p.stat().st_size,"Public download exceeds expected size")
        require(count==p.stat().st_size and h.hexdigest()==sha(p),"Public asset download mismatch")
    print("PUBLIC_STABLE_RELEASE_VERIFIED",public["html_url"],evidence["sha256"],flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("action",choices=("stage","publish"))
    p.add_argument("--source",required=True);p.add_argument("--before");p.add_argument("--directory",type=Path,required=True)
    a=p.parse_args()
    if a.action=="stage": stage(a.source,a.directory)
    else: publish(a.source,a.before,a.directory)
