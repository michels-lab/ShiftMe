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

def norm(value):
    return value.replace("\r\n","\n").replace("\r","\n").lstrip("\ufeff").strip()

def exercise(setup,lang,out,digest,folder,*,install=False):
    wanted=Path("LICENSE."+("es" if lang=="spanish" else "en")+".txt").read_text(encoding="utf-8")
    other=Path("LICENSE."+("en" if lang=="spanish" else "es")+".txt").read_text(encoding="utf-8")
    target=folder/(lang+("-install" if install else "-cancel"))
    if top("TWizardForm"):
        raise RuntimeError("Another installer window already exists")
    p=subprocess.Popen([str(setup),"/LANG="+lang,"/NORESTART","/DIR="+str(target)])
    try:
        hwnd=wait(lambda: (top("TWizardForm") or [None])[0])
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
            for _ in range(8):
                control=wait(lambda:button(hwnd,install_labels) or button(hwnd,next_labels))
                if not user.IsWindowEnabled(control):
                    raise RuntimeError("Interactive wizard navigation blocked")
                if text(control).replace("&","").strip().casefold() in install_labels:
                    click(control)
                    break
                click(control)
            else:
                raise RuntimeError("Interactive Install action not reached")
            finish=wait(lambda:button(hwnd,finish_labels),120)
            shot3=capture(hwnd,out,"install-"+lang,"finished",digest)
            click(finish)
            if p.wait(timeout=30)!=0 or not (target/"ShiftMe.exe").is_file():
                raise RuntimeError("Interactive accepted installation failed")
            uninstall=target/"unins000.exe"
            if not uninstall.is_file():
                raise RuntimeError("Interactive uninstaller missing")
            rc=subprocess.run([str(uninstall),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART"],timeout=120).returncode
            if rc!=0:
                raise RuntimeError("Interactive fixture uninstall failed")
            wait(lambda:not (target/"ShiftMe.exe").exists(),30)
            return {"language":lang,"interactive_install":True,"uninstall":True,"screenshots":[shot1,shot2,shot3]}
        # Cancel before copying, verify absence of target program.
        cancel=wait(lambda:button(hwnd,{"cancel","cancelar"}))
        click(cancel)
        def confirmation():
            for h in top("#32770"):
                b=button(h,{"yes","sí","si","ok","aceptar"})
                if b:
                    return b
            return None
        click(wait(confirmation,10))
        p.wait(timeout=30)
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
                result.append(exercise(setup,lang,out,digest,Path(tmp)))
                print("LOCALIZED_WIZARD_PASS",lang,flush=True)
            result.append(exercise(setup,"english",out,digest,Path(tmp),install=True))
            print("INTERACTIVE_INSTALL_PASS",flush=True)
    finally:
        (out/"wizard-evidence.json").write_text(json.dumps({"setup_sha256":digest,"results":result},indent=2)+"\n",encoding="utf-8")

if __name__=="__main__":
    main()
