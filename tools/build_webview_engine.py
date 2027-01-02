"""Build the standalone migration engine without Tcl/Tk or a GUI entrypoint."""
from pathlib import Path
import os
import subprocess
import sys
from tools.personal_worlds_bundle import build,verify_packaged
from tools.living_worlds_catalog_gate import verify_catalog,verify_packaged_catalog

ROOT=Path(__file__).resolve().parents[1]

def main():
    if os.name!="nt":
        raise SystemExit("Windows build host required")
    verify_catalog(ROOT)
    worlds=ROOT/"build"/"personal-worlds"
    expected=build(ROOT,worlds)
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--clean",
                    "--onedir","--console","--name","ShiftMeEngine","--paths",".",
                    "--exclude-module","tkinter","--exclude-module","_tkinter",
                    "--exclude-module","PIL.ImageTk","--add-data","branding;branding",
                    "--add-data","build/personal-worlds;personal-worlds","packaging/windows/engine_launch.py"],
                   cwd=ROOT,check=True)
    out=ROOT/"dist"/"ShiftMeEngine"
    if not (out/"ShiftMeEngine.exe").is_file():
        raise RuntimeError("Engine output missing")
    forbidden=[p for p in out.rglob("*") if p.name.lower() in ("_tcl_data","_tk_data","_tkinter.pyd","tcl86t.dll","tk86t.dll")]
    if forbidden:
        raise RuntimeError("GUI runtime was unexpectedly bundled with headless engine")
    if verify_packaged(worlds,out)!=expected:raise RuntimeError("Included world count changed")
    verify_packaged_catalog(ROOT,out)
    print("NATIVE_PERSONAL_WORLDS_VERIFIED",expected,flush=True)
    print("HEADLESS_ENGINE_BUILD_PASS",flush=True)

if __name__=="__main__":
    main()
