"""Exercise the real packaged executable's startup command and safe removal helper."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import subprocess
import time
from shiftme.install_lifecycle import APP_MUTEX
from shiftme.startup import Startup,command_for,registry_backend
from tools.windows_profile_continuity import fingerprint

def mutex_present():
    kernel=c.WinDLL("kernel32",use_last_error=True)
    open_mutex=kernel.OpenMutexW
    open_mutex.argtypes=(w.DWORD,w.BOOL,w.LPCWSTR)
    open_mutex.restype=w.HANDLE
    close=kernel.CloseHandle
    close.argtypes=(w.HANDLE,)
    close.restype=w.BOOL
    handle=open_mutex(0x00100000,False,APP_MUTEX)
    if handle:
        close(handle)
        return True
    if c.get_last_error()==2:
        return False
    raise c.WinError(c.get_last_error())

def exercise_startup(exe,profile,wait_window,find_window,find_tray,post):
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise RuntimeError("Hosted runner only")
    env={**os.environ,"LOCALAPPDATA":str(profile)}
    root=Path(profile)/"ShiftMe"
    before=fingerprint(root)
    read,write,delete=registry_backend()
    if read() is not None or mutex_present():
        raise RuntimeError("Existing startup entry or app mutex; refuse mutation")
    startup=Startup(command_for(exe),read,write,delete)
    foreign=r'"C:\ShiftMe-QA-foreign\ShiftMe.exe" --background'
    checks=[]
    process=None
    def cleanup(code):
        result=subprocess.run([str(exe),"--remove-owned-startup"],cwd=exe.parent,env=env,timeout=20)
        if result.returncode!=code:
            raise RuntimeError(f"Cleanup expected {code}, got {result.returncode}")
    try:
        # The real registered command must launch the same normal executable.
        startup.set_enabled(True)
        process=subprocess.Popen(startup.command,cwd=exe.parent,env=env)
        deadline=time.monotonic()+30
        tray=None
        while time.monotonic()<deadline:
            if process.poll() is not None:
                raise RuntimeError("Background startup exited early")
            tray=find_tray(process.pid)
            if tray and mutex_present() and not find_window(process.pid,"ShiftMe"):
                break
            time.sleep(.2)
        else:
            raise RuntimeError("Background startup did not hide with confirmed app presence")
        checks.append("BACKGROUND_AND_MUTEX_PASS")
        cleanup(1)
        if startup.state()!="on":
            raise RuntimeError("Busy app startup entry changed")
        checks.append("BUSY_CLEANUP_REFUSED")
        duplicate=subprocess.run([str(exe),"--background"],cwd=exe.parent,env=env,timeout=20)
        if duplicate.returncode!=0 or find_window(process.pid,"ShiftMe"):
            raise RuntimeError("Duplicate background launch changed visibility")
        checks.append("DUPLICATE_BACKGROUND_NOOP_PASS")
        duplicate=subprocess.run([str(exe)],cwd=exe.parent,env=env,timeout=20)
        if duplicate.returncode!=0:
            raise RuntimeError("Duplicate foreground launch did not exit successfully")
        home=wait_window(process,"ShiftMe",15)
        checks.append("DUPLICATE_FOREGROUND_REOPEN_PASS")
        if not post(home,0x0010,0,0) or process.wait(timeout=30)!=0:
            raise RuntimeError("Could not close reopened app")
        if mutex_present():
            raise RuntimeError("App presence leaked after process exit")
        checks.append("REOPEN_AND_CLEAN_EXIT_PASS")
        cleanup(0)
        if read() is not None:
            raise RuntimeError("Owned startup entry was not removed")
        checks.append("OWNED_STARTUP_REMOVED")
        write(foreign)
        cleanup(0)
        if read()!=foreign:
            raise RuntimeError("Foreign startup entry changed")
        checks.append("FOREIGN_STARTUP_PRESERVED")
        if fingerprint(root)!=before:
            raise RuntimeError("Permanent profile bytes changed")
        checks.append("PROFILE_UNCHANGED")
        return checks
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        value=read()
        if value in (startup.command,foreign):
            delete()
