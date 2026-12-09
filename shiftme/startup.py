"""Explicit per-user registration, only for the normal packaged executable."""
from pathlib import Path
import os
import subprocess
import sys

RUN_KEY=r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME="ShiftMe"

class Startup:
    def __init__(self,command,read,write,delete):
        self.command=command
        self.read,self.write,self.delete=read,write,delete
    def state(self):
        value=self.read()
        return "off" if value is None else "on" if value==self.command else "conflict"
    def set_enabled(self,enabled):
        if type(enabled) is not bool:
            raise ValueError("Expected explicit startup preference")
        state=self.state()
        if state=="conflict":
            raise ValueError("Existe otra entrada ShiftMe; no será reemplazada ni eliminada.")
        if enabled and state=="off":
            self.write(self.command)
        elif not enabled and state=="on":
            self.delete()
        if self.state()!=("on" if enabled else "off"):
            raise OSError("No se pudo verificar la entrada de inicio.")

def command_for(executable):
    p=Path(executable).resolve(strict=True)
    if not p.is_file() or p.name.casefold()!="shiftme.exe":
        raise ValueError("Se requiere el ejecutable normal ShiftMe.exe.")
    return subprocess.list2cmdline([str(p),"--background"])

def registry_backend(key_path=RUN_KEY,name=VALUE_NAME):
    import winreg
    def read():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key_path,0,winreg.KEY_QUERY_VALUE) as key:
                value,kind=winreg.QueryValueEx(key,name)
                return value if kind==winreg.REG_SZ and isinstance(value,str) else ("foreign",kind)
        except FileNotFoundError:
            return None
    def write(value):
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,key_path,0,winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key,name,0,winreg.REG_SZ,value)
    def delete():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key_path,0,winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key,name)
    return read,write,delete

def installed_startup():
    if os.name!="nt" or not getattr(sys,"frozen",False):
        return None
    return Startup(command_for(sys.executable),*registry_backend())
