"""Native notification area with confirmed Shell_NotifyIcon registration.
All Tk operations remain on the GUI thread; native callbacks enqueue actions.
"""
from queue import Queue
import os
import threading
import tempfile
from pathlib import Path
from .product_brand import write_ico

class NativeTray:
    def __init__(self):
        self.events=Queue()
        self._thread=None
        self._hwnd=None
        self._closing=threading.Event()
    def start(self):
        if self._thread is not None:
            raise RuntimeError("Tray already started")
        self._thread=threading.Thread(target=self._run,name="ShiftMeTray",daemon=True)
        self._thread.start()
    def stop(self):
        self._closing.set()
        hwnd=self._hwnd
        if hwnd and os.name=="nt":
            import ctypes as c
            from ctypes import wintypes as w
            post=c.WinDLL("user32",use_last_error=True).PostMessageW
            post.argtypes=(w.HWND,w.UINT,w.WPARAM,w.LPARAM)
            post.restype=w.BOOL
            post(hwnd,0x0010,0,0)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=3)
    def _run(self):
        try:
            self._native()
        except Exception as exc:
            self.events.put(("error",str(exc)))
        finally:
            self._hwnd=None
            self.events.put(("stopped",None))
    def _native(self):
        if os.name!="nt":
            raise RuntimeError("La bandeja requiere Windows.")
        import ctypes as c
        from ctypes import wintypes as w
        import uuid
        user=c.WinDLL("user32",use_last_error=True)
        kernel=c.WinDLL("kernel32",use_last_error=True)
        shell=c.WinDLL("shell32",use_last_error=True)
        H=w.HANDLE
        L=c.c_ssize_t
        PROC=c.WINFUNCTYPE(L,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
        class WC(c.Structure):
            _fields_=[("style",w.UINT),("proc",PROC),("cls",c.c_int),("extra",c.c_int),
                      ("instance",H),("icon",H),("cursor",H),("brush",H),
                      ("menu",w.LPCWSTR),("name",w.LPCWSTR)]
        class GUID(c.Structure):
            _fields_=[("a",w.DWORD),("b",w.WORD),("c",w.WORD),("d",c.c_ubyte*8)]
        class NID(c.Structure):
            _fields_=[("size",w.DWORD),("hwnd",w.HWND),("id",w.UINT),("flags",w.UINT),
                      ("message",w.UINT),("icon",H),("tip",w.WCHAR*128),("state",w.DWORD),
                      ("mask",w.DWORD),("info",w.WCHAR*256),("version",w.UINT),
                      ("title",w.WCHAR*64),("infoflags",w.DWORD),("guid",GUID),("balloon",H)]
        def bind(lib,name,args,result):
            fn=getattr(lib,name); fn.argtypes=args; fn.restype=result; return fn
        module=bind(kernel,"GetModuleHandleW",(w.LPCWSTR,),H)(None)
        register=bind(user,"RegisterClassW",(c.POINTER(WC),),w.WORD)
        unregister=bind(user,"UnregisterClassW",(w.LPCWSTR,H),w.BOOL)
        create=bind(user,"CreateWindowExW",(w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,c.c_int,c.c_int,c.c_int,c.c_int,w.HWND,H,H,c.c_void_p),w.HWND)
        default=bind(user,"DefWindowProcW",(w.HWND,w.UINT,w.WPARAM,w.LPARAM),L)
        destroy=bind(user,"DestroyWindow",(w.HWND,),w.BOOL)
        quitmsg=bind(user,"PostQuitMessage",(c.c_int,),None)
        getmsg=bind(user,"GetMessageW",(c.POINTER(w.MSG),w.HWND,w.UINT,w.UINT),c.c_int)
        translate=bind(user,"TranslateMessage",(c.POINTER(w.MSG),),w.BOOL)
        dispatch=bind(user,"DispatchMessageW",(c.POINTER(w.MSG),),L)
        post=bind(user,"PostMessageW",(w.HWND,w.UINT,w.WPARAM,w.LPARAM),w.BOOL)
        notify=bind(shell,"Shell_NotifyIconW",(w.DWORD,c.POINTER(NID)),w.BOOL)
        load_image=bind(user,"LoadImageW",(H,w.LPCWSTR,w.UINT,c.c_int,c.c_int,w.UINT),H)
        destroy_icon=bind(user,"DestroyIcon",(H,),w.BOOL)
        metrics=bind(user,"GetSystemMetrics",(c.c_int,),c.c_int)
        menu_create=bind(user,"CreatePopupMenu",(),H)
        menu_add=bind(user,"AppendMenuW",(H,w.UINT,c.c_size_t,w.LPCWSTR),w.BOOL)
        menu_track=bind(user,"TrackPopupMenu",(H,w.UINT,c.c_int,c.c_int,c.c_int,w.HWND,c.c_void_p),w.BOOL)
        menu_destroy=bind(user,"DestroyMenu",(H,),w.BOOL)
        cursor=bind(user,"GetCursorPos",(c.POINTER(w.POINT),),w.BOOL)
        foreground=bind(user,"SetForegroundWindow",(w.HWND,),w.BOOL)
        taskbar=bind(user,"RegisterWindowMessageW",(w.LPCWSTR,),w.UINT)("TaskbarCreated")
        callback=0x8000+37
        if not module or not taskbar:
            raise OSError("No se pudo preparar la bandeja.")
        with tempfile.TemporaryDirectory(prefix="shiftme-tray-icon-") as folder:
            ico=write_ico(Path(folder)/"ShiftMe.ico")
            icon=load_image(None,str(ico),1,metrics(49),metrics(50),0x10)
            if not icon:
                raise OSError("No se pudo cargar el icono Horizon.")
        nid=NID(); nid.size=c.sizeof(NID); nid.id=1; nid.flags=7
        nid.message=callback; nid.icon=icon; nid.tip="ShiftMe"
        registered=False
        def popup(hwnd):
            menu=menu_create()
            if not menu: raise OSError("No se pudo abrir el menú.")
            try:
                for ident,label in enumerate(("Abrir ShiftMe","Pausar","Reactivar","Salir"),1):
                    if not menu_add(menu,0,ident,label): raise OSError("Menú no disponible.")
                pt=w.POINT()
                if not cursor(c.byref(pt)): raise OSError("Cursor no disponible.")
                foreground(hwnd)
                selected=menu_track(menu,0x0102,pt.x,pt.y,0,hwnd,None)
                if 1<=selected<=4:
                    self.events.put((("open","pause","resume","quit")[selected-1],None))
                post(hwnd,0,0,0)
            finally:
                menu_destroy(menu)
        @PROC
        def wndproc(hwnd,msg,wp,lp):
            nonlocal registered
            try:
                if msg==callback:
                    if lp==0x0203: self.events.put(("open",None))
                    elif lp in (0x0205,0x007B): popup(hwnd)
                    return 0
                if msg==0x0218 and wp in (7,18):
                    self.events.put(("system-resume",None))
                    return 1
                if msg==0x007E:
                    self.events.put(("display-change",None))
                    return 0
                if msg==taskbar:
                    registered=bool(notify(0,c.byref(nid)))
                    self.events.put(("ready",None) if registered else ("error","Bandeja no recuperada"))
                    return 0
                if msg==0x0010:
                    destroy(hwnd); return 0
                if msg==0x0002:
                    if registered: notify(2,c.byref(nid)); registered=False
                    quitmsg(0); return 0
            except Exception as exc:
                self.events.put(("error",str(exc)))
            return default(hwnd,msg,wp,lp)
        name="ShiftMeTray_"+uuid.uuid4().hex
        wc=WC(); wc.proc=wndproc; wc.instance=module; wc.name=name
        if not register(c.byref(wc)):
            error=c.get_last_error()
            destroy_icon(icon)
            raise c.WinError(error)
        hwnd=None
        try:
            hwnd=create(0,name,"ShiftMe tray",0,0,0,0,0,None,None,module,None)
            if not hwnd: raise c.WinError(c.get_last_error())
            self._hwnd=hwnd; nid.hwnd=hwnd
            if self._closing.is_set(): return
            registered=bool(notify(0,c.byref(nid)))
            if not registered: raise OSError("Windows no confirmó el icono de bandeja.")
            self.events.put(("ready",None))
            if self._closing.is_set(): post(hwnd,0x0010,0,0)
            msg=w.MSG()
            while True:
                result=getmsg(c.byref(msg),None,0,0)
                if result==-1: raise c.WinError(c.get_last_error())
                if result==0: break
                translate(c.byref(msg)); dispatch(c.byref(msg))
        finally:
            if registered: notify(2,c.byref(nid)); registered=False
            if hwnd: destroy(hwnd)
            unregister(name,module)
            destroy_icon(icon)
