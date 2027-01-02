"""Build the standalone migration engine without Tcl/Tk or a GUI entrypoint."""
from pathlib import Path
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def main():
    if os.name!="nt":
        raise SystemExit("Windows build host required")
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--clean",
                    "--onedir","--console","--name","ShiftMeEngine","--paths",".",
                    "--exclude-module","tkinter","--exclude-module","_tkinter",
                    "--exclude-module","PIL.ImageTk","packaging/windows/engine_launch.py"],
                   cwd=ROOT,check=True)
    out=ROOT/"dist"/"ShiftMeEngine"
    if not (out/"ShiftMeEngine.exe").is_file():
        raise RuntimeError("Engine output missing")
    forbidden=[p for p in out.rglob("*") if p.name.lower() in ("_tcl_data","_tk_data","_tkinter.pyd","tcl86t.dll","tk86t.dll")]
    if forbidden:
        raise RuntimeError("GUI runtime was unexpectedly bundled with headless engine")
    print("HEADLESS_ENGINE_BUILD_PASS",flush=True)

if __name__=="__main__":
    main()
