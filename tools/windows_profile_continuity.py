"""Actual normal packaged executable profile continuity on hosted Windows."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from shiftme.art import scene
from shiftme.core import PHASES, Schedule, Settings, load_settings, save_settings
from shiftme.library import create_theme, originals

def fingerprint(root):
    files=[root/"settings.json", *sorted((root/"themes").rglob("*"))]
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files if p.is_file()}

def exercise_profile(extracted, exe_name, profile, wait_window, close_window):
    root=Path(profile)/"ShiftMe"
    images={p:scene(p,32,18) for p in PHASES}
    theme=create_theme(root,"Packaged continuity",images)
    expected=Settings(Schedule(("00:40","05:10","08:20","12:15","16:30","21:40")),theme,False,"fill")
    save_settings(root,expected)
    before=fingerprint(root)
    if len(before)!=2+2*len(PHASES):
        raise RuntimeError("Fixture does not contain all permanent theme files")
    results=[]
    with tempfile.TemporaryDirectory(prefix="shiftme-relocated-package-") as tmp:
        moved=Path(tmp)/"package with spaces"
        shutil.copytree(extracted,moved)
        for label,package in (("initial",extracted),("relocated",moved)):
            cache=root/"generated"
            if cache.exists():
                shutil.rmtree(cache)
            env={**os.environ,"LOCALAPPDATA":str(profile)}
            process=subprocess.Popen([str(package/exe_name)],cwd=package,env=env)
            try:
                home=wait_window(process,"ShiftMe")
                if not close_window(home):
                    raise RuntimeError("Could not request normal window close")
                if process.wait(timeout=30)!=0:
                    raise RuntimeError("Profile launch did not exit cleanly")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=10)
            if fingerprint(root)!=before or load_settings(root)!=expected:
                raise RuntimeError("Permanent data changed across packaged launch")
            if originals(root,theme)!=("Packaged continuity",images):
                raise RuntimeError("Original images not retained byte-for-byte")
            results.append({"stage":label,"permanent_files":len(before),"automatic":False})
    return results
