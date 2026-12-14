"""Native notification area with confirmed Shell_NotifyIcon registration.
All Tk operations remain on the GUI thread; native callbacks enqueue actions.
"""
from queue import Queue
import os
import threading
import tempfile
from pathlib import Path
from .product_brand import write_ico

class TrayRegistration:
    """Single owner of icon availability and bounded retry scheduling.

    All methods execute on the native message thread. A loss is reported
    once, an icon is ready only after Shell_NotifyIcon confirms it, and
    retries never block the message pump.
    """
    DELAYS=(1,2,4,8,15,30)

    def __init__(self,add,modify,remove,arm,disarm,emit):
        self.add,self.modify,self.remove=add,modify,remove
        self.arm,self.disarm,self.emit=arm,disarm,emit
        self.ready=False
        self.pending=False
        self.closed=False
        self.loss_reported=False
        self.attempted=False
        self.failures=0

    def cancel_retry(self):
        if self.pending:
            self.pending=False
            self.disarm()

    def reconcile(self,*,restart=False):
        if self.closed:
            return
        if restart:
            self.cancel_retry()
            self.ready=False
            self.failures=0
        elif self.ready or self.pending:
            return
        self.attempted=True
        # MODIFY can confirm an existing own icon after duplicate
        # TaskbarCreated messages; the HWND/id pair is process-owned.
        if self.add() or self.modify():
            self.ready=True
            self.loss_reported=False
            self.failures=0
            self.emit("ready",None)
            return
        self.ready=False
        if not self.loss_reported:
            self.loss_reported=True
            self.emit("error","Bandeja no disponible; se reintentará sin ocultar la ventana.")
        seconds=self.DELAYS[min(self.failures,len(self.DELAYS)-1)]
        self.failures=min(self.failures+1,len(self.DELAYS))
        self.arm(seconds)
        self.pending=True

    def retry(self):
        if self.closed or not self.pending:
            return
        self.cancel_retry()
        self.reconcile()

    def close(self):
        if self.closed:
            return
        self.closed=True
        self.cancel_retry()
        if self.attempted:
            self.remove()
        self.ready=False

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
            # Dismiss any native popup's modal loop before the close message.
            post(hwnd,0x001f,0,0)  # WM_CANCELMODE
            post(hwnd,0x0010,0,0)  # WM_CLOSE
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
        wts=c.WinDLL("wtsapi32",use_last_error=True)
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
        session_register=bind(wts,"WTSRegisterSessionNotification",(w.HWND,w.DWORD),w.BOOL)
        session_unregister=bind(wts,"WTSUnRegisterSessionNotification",(w.HWND,),w.BOOL)
        taskbar=bind(user,"RegisterWindowMessageW",(w.LPCWSTR,),w.UINT)("TaskbarCreated")
        set_timer=bind(user,"SetTimer",(w.HWND,c.c_size_t,w.UINT,c.c_void_p),c.c_size_t)
        kill_timer=bind(user,"KillTimer",(w.HWND,c.c_size_t),w.BOOL)
        end_menu=bind(user,"EndMenu",(),w.BOOL)
        callback=0x8000+37
        retry_timer=0x534D
        if not module or not taskbar:
            raise OSError("No se pudo preparar la bandeja.")
        with tempfile.TemporaryDirectory(prefix="shiftme-tray-icon-") as folder:
            ico=write_ico(Path(folder)/"ShiftMe.ico")
            icon=load_image(None,str(ico),1,metrics(49),metrics(50),0x10)
            if not icon:
                raise OSError("No se pudo cargar el icono Horizon.")
        nid=NID(); nid.size=c.sizeof(NID); nid.id=1; nid.flags=7
        nid.message=callback; nid.icon=icon; nid.tip="ShiftMe"
        registration=None
        menu_open=False
        close_pending=False
        def popup(hwnd):
            nonlocal menu_open
            if self._closing.is_set() or menu_open:
                return
            menu=menu_create()
            if not menu: raise OSError("No se pudo abrir el menú.")
            try:
                for ident,label in enumerate(("Abrir ShiftMe","Pausar","Reactivar","Salir"),1):
                    if not menu_add(menu,0,ident,label): raise OSError("Menú no disponible.")
                pt=w.POINT()
                if not cursor(c.byref(pt)): raise OSError("Cursor no disponible.")
                foreground(hwnd)
                menu_open=True
                selected=menu_track(menu,0x0102,pt.x,pt.y,0,hwnd,None)
                if not self._closing.is_set() and not close_pending and 1<=selected<=4:
                    self.events.put((("open","pause","resume","quit")[selected-1],None))
                post(hwnd,0,0,0)
            finally:
                menu_open=False
                menu_destroy(menu)
                if close_pending or self._closing.is_set():
                    post(hwnd,0x0010,0,0)
        @PROC
        def wndproc(hwnd,msg,wp,lp):
            nonlocal close_pending,session_registered
            try:
                if msg==callback:
                    if lp==0x0203: self.events.put(("open",None))
                    elif lp in (0x0205,0x007B): popup(hwnd)
                    return 0
                if msg==0x0218 and wp in (7,18):
                    self.events.put(("system-resume",None))
                    return 1
                if msg==0x02B1 and wp==8:  # WTS_SESSION_UNLOCK
                    self.events.put(("session-unlock",None))
                    return 0
                if msg==0x007E:
                    self.events.put(("display-change",None))
                    return 0
                if msg==taskbar:
                    if registration is not None and not self._closing.is_set():
                        registration.reconcile(restart=True)
                    return 0
                if msg==0x0113 and wp==retry_timer:
                    if registration is not None and not self._closing.is_set():
                        registration.retry()
                    return 0
                if msg==0x001f and menu_open:
                    end_menu()
                    return 0
                if msg==0x0010:
                    close_pending=True
                    if menu_open:
                        end_menu()
                    else:
                        destroy(hwnd)
                    return 0
                if msg==0x0002:
                    if session_registered:
                        session_unregister(hwnd)
                        session_registered=False
                    if registration is not None:
                        registration.close()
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
        session_registered=False
        try:
            hwnd=create(0,name,"ShiftMe tray",0,0,0,0,0,None,None,module,None)
            if not hwnd: raise c.WinError(c.get_last_error())
            self._hwnd=hwnd; nid.hwnd=hwnd
            if self._closing.is_set(): return
            # Current session only; optional when Terminal Services is not ready.
            # Resume/display notifications and timer reconciliation remain active.
            session_registered=bool(session_register(hwnd,0))
            def arm(seconds):
                if not set_timer(hwnd,retry_timer,seconds*1000,None):
                    raise OSError("No se pudo programar la recuperación de bandeja.")
            registration=TrayRegistration(
                lambda:bool(notify(0,c.byref(nid))),
                lambda:bool(notify(1,c.byref(nid))),
                lambda:notify(2,c.byref(nid)),
                arm,lambda:kill_timer(hwnd,retry_timer),
                lambda event,detail:self.events.put((event,detail)))
            registration.reconcile()
            if self._closing.is_set(): post(hwnd,0x0010,0,0)
            msg=w.MSG()
            while True:
                result=getmsg(c.byref(msg),None,0,0)
                if result==-1: raise c.WinError(c.get_last_error())
                if result==0: break
                translate(c.byref(msg)); dispatch(c.byref(msg))
        finally:
            if registration is not None:
                registration.close()
            if hwnd and session_registered:
                session_unregister(hwnd)
            if hwnd: destroy(hwnd)
            unregister(name,module)
            destroy_icon(icon)
