"""Exercise the actual localized Inno license page on a disposable hosted Windows desktop."""
import argparse
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from tools.windows_package_smoke import user,ENUM,capture,sha,title
from tools.windows_installed_smoke import launch
from shiftme.install_lifecycle import setup_active
from tools.windows_packaged_startup import mutex_present

user.EnumChildWindows.argtypes=(w.HWND,ENUM,w.LPARAM)
user.EnumChildWindows.restype=w.BOOL
user.GetClassNameW.argtypes=(w.HWND,w.LPWSTR,c.c_int)
user.GetClassNameW.restype=c.c_int
user.IsWindowEnabled.argtypes=(w.HWND,)
user.IsWindowEnabled.restype=w.BOOL
user.SendMessageW.argtypes=(w.HWND,w.UINT,w.WPARAM,w.LPARAM)
user.SendMessageW.restype=c.c_ssize_t

def cls(hwnd):
    b=c.create_unicode_buffer(256)
    user.GetClassNameW(hwnd,b,256)
    return b.value

def children(hwnd):
    found=[]
    @ENUM
    def visit(h,_):
        if user.IsWindowVisible(h):
            found.append(h)
        return True
    user.EnumChildWindows(hwnd,visit,0)
    return found

def text(hwnd):
    size=user.SendMessageW(hwnd,0x000E,0,0)
    if size<0 or size>100000:
        return ""
    buf=c.create_unicode_buffer(size+1)
    user.SendMessageW(hwnd,0x000D,size+1,c.addressof(buf))
    return buf.value

def top(cls_name):
    found=[]
    @ENUM
    def visit(h,_):
        if user.IsWindowVisible(h) and cls(h)==cls_name:
            found.append(h)
        return True
    user.EnumWindows(visit,0)
    return found

def wait(fn,seconds=30):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        result=fn()
        if result:
            return result
        time.sleep(.2)
    raise RuntimeError("Expected actual installer control not visible")

def button(hwnd,labels):
    matches=[h for h in children(hwnd) if text(h).replace("&","").strip().casefold() in labels]
    return matches[0] if len(matches)==1 else None

def click(hwnd):
    # Use real mouse input; control classes in Inno need not implement BM_CLICK.
    from tools.windows_package_smoke import rect
    a,b,d,e=rect(hwnd)
    user.SetCursorPos((a+d)//2,(b+e)//2)
    user.mouse_event(2,0,0,0,0)
    user.mouse_event(4,0,0,0,0)
    time.sleep(.3)

def cancel_wizard(hwnd, process):
    click(wait(lambda:button(hwnd,{"cancel","cancelar"})))
    def confirmation():
        for h in top("#32770"):
            b=button(h,{"yes","sí","si","ok","aceptar"})
            if b:
                return b
        return None
    click(wait(confirmation,10))
    process.wait(timeout=30)
    wait(lambda:not setup_active(),10)


def verify_installed_setup_exclusion(setup,exe,target,env):
    """Actual second Setup owns the mutex; the installed EXE must not start."""
    if setup_active() or mutex_present() or top("TWizardForm"):
        raise RuntimeError("Existing Setup/app instance")
    p=subprocess.Popen([str(setup),"/LANG=english","/NORESTART","/SP-","/DIR="+str(target)],env=env)
    try:
        hwnd=wait(lambda:(top("TWizardForm") or [None])[0])
        if not setup_active():
            raise RuntimeError("Real Setup did not own its lifecycle guard")
        rival=subprocess.run([str(exe),"--background"],cwd=exe.parent,env=env,timeout=20)
        if rival.returncode!=1 or mutex_present():
            raise RuntimeError("Installed app started during real Setup")
        cancel_wizard(hwnd,p)
        if not exe.is_file() or setup_active():
            raise RuntimeError("Cancel changed installed app or leaked Setup guard")
        return True
    finally:
        if p.poll() is None:
            p.kill(); p.wait(timeout=10)


def known_folder(identifier):
    from uuid import UUID
    class GUID(c.Structure):
        _fields_=[("a",c.c_uint32),("b",c.c_uint16),("c",c.c_uint16),("d",c.c_ubyte*8)]
    guid=GUID.from_buffer_copy(UUID(identifier).bytes_le)
    shell=c.WinDLL("shell32",use_last_error=True)
    ole=c.WinDLL("ole32",use_last_error=True)
    fn=shell.SHGetKnownFolderPath
    fn.argtypes=(c.POINTER(GUID),w.DWORD,w.HANDLE,c.POINTER(c.c_void_p))
    fn.restype=c.c_int32
    free=ole.CoTaskMemFree; free.argtypes=(c.c_void_p,); free.restype=None
    path=c.c_void_p()
    try:
        if fn(c.byref(guid),0,None,c.byref(path))<0 or not path:
            raise RuntimeError("Known user shell folder unavailable")
        return Path(c.wstring_at(path))
    finally:
        if path: free(path)

def shortcut_target(link):
    if not link.is_file():
        raise RuntimeError("Expected actual shortcut missing")
    env={**os.environ,"SHIFTME_QA_LINK":str(link)}
    code="$ErrorActionPreference='Stop'; $s=New-Object -ComObject WScript.Shell; $s.CreateShortcut($env:SHIFTME_QA_LINK).TargetPath"
    result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",code],env=env,capture_output=True,text=True,timeout=20,check=True)
    return Path(result.stdout.strip())

def checked_link(link,target):
    observed=shortcut_target(link)
    if not observed.is_file() or not os.path.samefile(observed,target):
        raise RuntimeError("Shortcut points to unexpected executable")

def checklist(hwnd,terms,*,fallback_counts):
    """Read native list strings where supported; otherwise require one
    unambiguous Inno checklist and known fixture item count.
    """
    style=user.GetWindowLongW; style.argtypes=(w.HWND,c.c_int); style.restype=w.LONG
    lists=[]
    matches=[]
    for h in children(hwnd):
        if "checklistbox" not in cls(h).casefold():
            continue
        count=user.SendMessageW(h,0x018B,0,0) # LB_GETCOUNT
        if not 1<=count<=20: continue
        lists.append((h,count))
        if not style(h,-16)&0x0040: # LBS_HASSTRINGS
            continue
        for index in range(count):
            size=user.SendMessageW(h,0x018A,index,0)
            if not 1<=size<=2000: continue
            buf=c.create_unicode_buffer(size+1)
            if user.SendMessageW(h,0x0189,index,c.addressof(buf))<0: continue
            label=buf.value.replace("&","").strip()
            if any(term in label.casefold() for term in terms):
                matches.append((h,index,label,"native-text"))
    if len(matches)==1:
        return matches[0]
    if not matches and len(lists)==1 and lists[0][1] in fallback_counts:
        h,count=lists[0]
        # The governed fixture has one task and at most its group header.
        return h,count-1,None,"fixture-count-and-screen"
    return None

def select_item(hwnd,index):
    rect=w.RECT()
    if user.SendMessageW(hwnd,0x0198,index,c.addressof(rect))<0: # LB_GETITEMRECT
        raise RuntimeError("Cannot locate actual checklist item")
    point=w.POINT(rect.left+9,(rect.top+rect.bottom)//2)
    user.ClientToScreen.argtypes=(w.HWND,c.POINTER(w.POINT))
    user.ClientToScreen.restype=w.BOOL
    if not user.ClientToScreen(hwnd,c.byref(point)):
        raise RuntimeError("Cannot locate checklist on screen")
    user.SetCursorPos(point.x,point.y)
    user.mouse_event(2,0,0,0,0); user.mouse_event(4,0,0,0,0)
    time.sleep(.3)

def notepad_pids():
    import csv
    raw=subprocess.check_output(["tasklist.exe","/FO","CSV","/NH","/FI","IMAGENAME eq notepad.exe"],text=True,timeout=20)
    return {row[1] for row in csv.reader(raw.splitlines()) if len(row)>=2 and row[0].casefold()=="notepad.exe"}

def norm(value):
    return value.replace("\r\n","\n").replace("\r","\n").lstrip("\ufeff").strip()

def exercise(setup,lang,out,digest,folder,*,install=False,desktop_shortcut=False,native=False):
    wanted=Path("LICENSE."+("es" if lang=="spanish" else "en")+".txt").read_text(encoding="utf-8")
    other=Path("LICENSE."+("en" if lang=="spanish" else "es")+".txt").read_text(encoding="utf-8")
    target=folder/(lang+("-install" if install else "-cancel"))
    if top("TWizardForm"):
        raise RuntimeError("Another installer window already exists")
    desktop=programs=None
    env=dict(os.environ)
    if install:
        desktop=known_folder("B4BFCC3A-DB2C-424C-B029-7FE99A87C641")/"ShiftMe.lnk"
        programs=known_folder("A77F5D77-2E2B-44C3-A6A2-ABA601054A51")/"ShiftMe.lnk"
        if desktop.exists() or programs.exists():
            raise RuntimeError("Existing ShiftMe shortcut; refuse fixture mutation")
        profile=folder/("profile-"+lang); profile.mkdir()
        env["LOCALAPPDATA"]=str(profile)
    p=subprocess.Popen([str(setup),"/LANG="+lang,"/NORESTART","/DIR="+str(target)],env=env)
    try:
        hwnd=wait(lambda: (top("TWizardForm") or [None])[0])
        if not setup_active():
            raise RuntimeError("Actual Setup lifecycle guard missing")
        next_labels={"next >","next","siguiente >","siguiente"}
        nxt=wait(lambda:button(hwnd,next_labels))
        if user.IsWindowEnabled(nxt):
            click(nxt)
        def license_control():
            for h in children(hwnd):
                value=text(h)
                if norm(value)==norm(wanted):
                    return h
            return None
        license_box=wait(license_control)
        if norm(text(license_box))==norm(other):
            raise RuntimeError("Wrong locale")
        nxt=wait(lambda:button(hwnd,next_labels))
        if user.IsWindowEnabled(nxt):
            raise RuntimeError("License Next not blocked before acceptance")
        shot1=capture(hwnd,out,("install-license-" if install else "license-")+lang,"declined",digest)
        radios=[h for h in children(hwnd) if "radio" in cls(h).casefold()]
        yes=[h for h in radios if text(h).replace("&","").strip().casefold().startswith(("i accept","acepto"))]
        if len(yes)!=1:
            raise RuntimeError("Acceptance radio missing: "+str([text(h) for h in radios]))
        click(yes[0])
        if not user.IsWindowEnabled(nxt):
            raise RuntimeError("Next not enabled after affirmative acceptance")
        shot2=capture(hwnd,out,("install-license-" if install else "license-")+lang,"accepted",digest)
        if install:
            click(nxt)
            install_labels={"install","instalar"}
            finish_labels={"finish","finalizar"}
            task=None
            task_shots=[]
            before_notepad=notepad_pids()
            for _ in range(8):
                control=wait(lambda:button(hwnd,install_labels) or button(hwnd,next_labels))
                if not user.IsWindowEnabled(control):
                    raise RuntimeError("Interactive wizard navigation blocked")
                if text(control).replace("&","").strip().casefold() in install_labels:
                    if task is None:
                        raise RuntimeError("Actual optional desktop task page missing")
                    click(control)
                    break
                found=checklist(hwnd,("desktop shortcut","escritorio"),fallback_counts=(1,2))
                if found is not None and task is None:
                    task=found
                    task_shots.append(capture(hwnd,out,"desktop-task-"+lang,"initial",digest))
                    if desktop_shortcut:
                        select_item(found[0],found[1])
                        task_shots.append(capture(hwnd,out,"desktop-task-"+lang,"selected",digest))
                click(control)
            else:
                raise RuntimeError("Interactive Install action not reached")
            finish=wait(lambda:button(hwnd,finish_labels),120)
            # Setup has no final-page Run options. Only visible checklist items
            # count: Inno may retain the hidden Desktop tasks checklist.
            if any("checklistbox" in cls(h).casefold() and user.IsWindowVisible(h)
                   and user.SendMessageW(h,0x018B,0,0)>0 for h in children(hwnd)):
                raise RuntimeError("Unexpected final-page checklist action")
            shot3=capture(hwnd,out,"install-"+lang,"finished",digest)
            click(finish)
            if p.wait(timeout=30)!=0 or not (target/"ShiftMe.exe").is_file():
                raise RuntimeError("Interactive accepted installation failed")
            exe=target/"ShiftMe.exe"
            uninstall=target/"unins000.exe"
            if not uninstall.is_file():
                raise RuntimeError("Interactive uninstaller missing")
            try:
                if desktop_shortcut:
                    checked_link(desktop,exe)
                elif desktop.exists():
                    raise RuntimeError("Unchecked desktop task created a shortcut")
                checked_link(programs,exe)
                if (target/"TaskbarPinning.txt").exists():
                    raise RuntimeError("Fresh setup installed obsolete taskbar guide")
                if notepad_pids()-before_notepad:
                    raise RuntimeError("Taskbar instructions unexpectedly opened")
                # Launch the actual accepted interactive installation, not a bundle.
                if native:
                    from tools.windows_native_installed_smoke import launch as native_launch
                    cycles=native_launch(exe,env,out,"wizard-"+lang)
                    picture=out/("wizard-"+lang+"-home.png")
                    installed_shot={"surface":"wizard-"+lang,"viewport":"installed","path":picture.name,
                                    "sha256":sha(picture),"candidate_artifact_sha256":digest,
                                    "restore_cycles":cycles}
                else:
                    installed_shot=launch(exe,env,out,"wizard-"+lang,digest)
                guard_verified=verify_installed_setup_exclusion(setup,exe,target,env) if lang=="english" else False
            finally:
                rc=subprocess.run([str(uninstall),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART"],env=env,timeout=120).returncode
                if rc!=0:
                    raise RuntimeError("Interactive fixture uninstall failed")
                wait(lambda:not exe.exists() and not desktop.exists() and not programs.exists(),30)
            return {"language":lang,"interactive_install":True,"installed_launch":True,
                    "desktop_shortcut_selected":desktop_shortcut,"desktop_shortcut_verified":True,
                    "start_menu_shortcut_verified":True,"taskbar_help_absent":True,"taskbar_guide_absent":True,"taskbar_instructions_did_not_open":True,
                    "uninstall":True,"installed_setup_exclusion_verified":guard_verified,"screenshots":[shot1,shot2,*task_shots,shot3,installed_shot]}
        # Cancel before copying, verify absence of target program.
        cancel_wizard(hwnd,p)
        if (target/"ShiftMe.exe").exists():
            raise RuntimeError("Files copied after cancellation")
        return {"language":lang,"full_text_match":True,"decline_blocked":True,"accept_enables_next":True,"cancel_no_copy":True,"screenshots":[shot1,shot2]}
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=10)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--setup",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--native",action="store_true")
    a=ap.parse_args()
    if os.name!="nt" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or os.environ.get("GITHUB_ACTIONS")!="true":
        raise SystemExit("Disposable hosted Windows only")
    out=a.out.resolve()
    out.mkdir(exist_ok=False,parents=True)
    setup=a.setup.resolve(strict=True)
    digest=sha(setup)
    result=[]
    try:
        with tempfile.TemporaryDirectory(prefix="shiftme-wizard-") as tmp:
            for lang in ("english","spanish"):
                result.append(exercise(setup,lang,out,digest,Path(tmp),native=a.native))
                print("LOCALIZED_WIZARD_PASS",lang,flush=True)
            for lang,desktop in (("english",False),("spanish",True)):
                result.append(exercise(setup,lang,out,digest,Path(tmp),install=True,desktop_shortcut=desktop,native=a.native))
                print("INTERACTIVE_INSTALL_LAUNCH_SHORTCUT_PASS",lang,desktop,flush=True)
    finally:
        (out/"wizard-evidence.json").write_text(json.dumps({"setup_sha256":digest,"results":result},indent=2)+"\n",encoding="utf-8")

if __name__=="__main__":
    main()
