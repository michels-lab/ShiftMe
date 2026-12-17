"""Installed app native resume/display and wallpaper readback on hosted Windows."""
import os
from datetime import datetime
from pathlib import Path
import subprocess
import time
from PIL import Image, ImageChops
from shiftme.art import scene
from shiftme.core import PHASES, Settings, save_settings, theme_path
from shiftme.library import create_theme
from shiftme.windows import get_wallpaper, set_wallpaper
from tools.windows_package_smoke import wait_window, find_window, user, title
from tools.windows_profile_continuity import fingerprint

def equivalent(expected):
    observed=get_wallpaper()
    if not observed:
        return False
    if os.path.normcase(os.path.abspath(observed))==os.path.normcase(str(expected.resolve())):
        return True
    try:
        with Image.open(observed) as a, Image.open(expected) as b:
            return a.size==b.size and ImageChops.difference(a.convert("RGB"),b.convert("RGB")).getbbox() is None
    except OSError:
        return False

def until(predicate, timeout=30):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if predicate():
            return
        time.sleep(.2)
    raise RuntimeError("Installed native runtime did not reach expected state")

def exercise_resume(exe,stage,out,digest):
    if os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise RuntimeError("Hosted desktop only")
    original=get_wallpaper()
    if original and not Path(original).is_file():
        raise RuntimeError("Prior wallpaper cannot be restored")
    profile=stage/"native-message-profile"; profile.mkdir()
    root=profile/"ShiftMe"
    ident=create_theme(root,"Native message fixture",{p:scene(p,128,72) for p in PHASES})
    marker=stage/"external-marker.bmp"; marker.write_bytes(scene("day",91,57))
    env={**os.environ,"LOCALAPPDATA":str(profile)}
    checks=[]
    process=None
    def expected_now():
        settings=Settings(theme=ident)
        # SPI can expose the new path before the worker confirms it. Do
        # not inject an external wallpaper during that live transaction.
        if not equivalent(theme_path(root,ident,settings.schedule.phase(datetime.now()))):
            return False
        return title(hwnd)=="ShiftMe"
    try:
        for automatic in (True,False):
            save_settings(root,Settings(theme=ident,automatic=automatic))
            prior=fingerprint(root)
            set_wallpaper(str(marker))
            process=subprocess.Popen([str(exe)],cwd=exe.parent,env=env)
            hwnd=wait_window(process,"ShiftMe",45)
            until(lambda:find_window(process.pid,"ShiftMe tray",visible=False))
            tray=find_window(process.pid,"ShiftMe tray",visible=False)
            if automatic:
                until(expected_now)
                checks.append("INSTALLED_OPT_IN_INITIAL_APPLY")
            else:
                if not equivalent(marker):
                    raise RuntimeError("Paused startup changed wallpaper")
                checks.append("INSTALLED_PAUSED_STARTUP_UNCHANGED")
            for messages,label in (
                    (((0x0218,18,0),(0x0218,7,0),(0x007E,32,0)),"RESUME"),
                    (((0x02B1,8,0),),"SESSION_UNLOCK"),
                    (((0x007E,32,0),),"DISPLAY")):
                set_wallpaper(str(marker))
                if not equivalent(marker) or not all(user.PostMessageW(tray,msg,wp,lp) for msg,wp,lp in messages):
                    raise RuntimeError("Could not establish native-message fixture")
                if automatic:
                    try:
                        until(expected_now,15)
                    except RuntimeError as exc:
                        from shiftme.core import load_settings
                        raise RuntimeError(f"{label} failed: automatic={load_settings(root).automatic}, "
                                           f"busy={title(hwnd)!='ShiftMe'}, marker={equivalent(marker)}") from exc
                else:
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline:
                        if not equivalent(marker):
                            raise RuntimeError("Paused native event changed wallpaper")
                        time.sleep(.25)
                checks.append(label+("_RECONCILED" if automatic else "_PAUSED_UNCHANGED"))
            if not user.PostMessageW(hwnd,0x0010,0,0) or process.wait(timeout=30)!=0:
                raise RuntimeError("Installed native app failed normal exit")
            process=None
            if fingerprint(root)!=prior:
                raise RuntimeError("Native messages changed permanent settings or theme")
    finally:
        if process is not None and process.poll() is None:
            process.kill(); process.wait(timeout=10)
        set_wallpaper(original)
        if os.path.normcase(get_wallpaper())!=os.path.normcase(original):
            raise RuntimeError("Original desktop not restored")
    return {"setup_sha256":digest,"checks":checks+["DESKTOP_RESTORED"],"boundary":"injected native resume/display/unlock messages; no physical power, unlock or monitor acceptance"}
