from ui_wait import preview as wait_preview, wallpaper as wait_wallpaper, close as close_app
import os
import gc
from pathlib import Path
from queue import Queue
import tempfile
import unittest
import uuid
from shiftme.startup import Startup,command_for,registry_backend

class StartupTests(unittest.TestCase):
    def test_explicit_idempotent_and_foreign_value_preserved(self):
        box={}; writes=[]
        def write(value):
            writes.append(value); box["value"]=value
        s=Startup("expected",lambda:box.get("value"),write,lambda:box.pop("value"))
        self.assertEqual(s.state(),"off"); self.assertEqual(writes,[])
        s.set_enabled(True); s.set_enabled(True)
        self.assertEqual(writes,["expected"])
        s.set_enabled(False); self.assertEqual(s.state(),"off")
        box["value"]="foreign"
        for choice in (True,False):
            with self.assertRaises(ValueError): s.set_enabled(choice)
        self.assertEqual(box["value"],"foreign")

    def test_command_is_exact_normal_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/"with spaces"; d.mkdir()
            p=d/"ShiftMe.exe"; p.write_bytes(b"fixture")
            self.assertIn('"',command_for(p))
            self.assertTrue(command_for(p).endswith(" --background"))
            other=d/"Other.exe"; other.write_bytes(b"fixture")
            with self.assertRaises(ValueError): command_for(other)

    def test_registry_failure_not_reported_as_success(self):
        s=Startup("expected",lambda:None,lambda v:None,lambda:None)
        with self.assertRaises(OSError): s.set_enabled(True)

@unittest.skipUnless(os.name=="nt" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted Windows only")
class NativeLifecycle(unittest.TestCase):
    def test_actual_registry_roundtrip_in_disposable_key(self):
        import winreg
        key=r"Software\ShiftMe-QA-"+uuid.uuid4().hex
        s=Startup("fixture --background",*registry_backend(key,"QA"))
        try:
            s.set_enabled(True); self.assertEqual(s.state(),"on")
            s.set_enabled(False); self.assertEqual(s.state(),"off")
        finally:
            try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
            except FileNotFoundError: pass

    def test_actual_native_message_dispatch(self):
        import ctypes as c
        from ctypes import wintypes as w
        from shiftme.tray import NativeTray
        tray=NativeTray(); tray.start()
        try:
            self.assertEqual(tray.events.get(timeout=15)[0],"ready")
            post=c.WinDLL("user32",use_last_error=True).PostMessageW
            post.argtypes=(w.HWND,w.UINT,w.WPARAM,w.LPARAM)
            post.restype=w.BOOL
            self.assertTrue(post(tray._hwnd,0x0218,18,0))
            def wait_event(expected):
                from time import monotonic
                deadline=monotonic()+10
                while monotonic()<deadline:
                    event,detail=tray.events.get(timeout=max(.1,deadline-monotonic()))
                    if event==expected:
                        return
                    if event in ("error","stopped"):
                        self.fail(str(detail))
                self.fail("Missing native event: "+expected)
            wait_event("system-resume")
            self.assertTrue(post(tray._hwnd,0x007E,32,0))
            wait_event("display-change")
            self.assertTrue(post(tray._hwnd,0x02B1,8,0))
            wait_event("session-unlock")
        finally:
            tray.stop()

    def test_native_profile_activation_event(self):
        from shiftme.activation import activation_receiver,notify_existing
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"profile"
            other=Path(tmp)/"different"
            with activation_receiver(root) as poll:
                self.assertFalse(poll())
                self.assertFalse(notify_existing(other,seconds=0))
                self.assertTrue(notify_existing(root,show=False))
                self.assertFalse(poll())
                self.assertTrue(notify_existing(root))
                self.assertTrue(poll())
                self.assertFalse(poll())
            self.assertFalse(notify_existing(root,seconds=0))

    def test_actual_notification_icon_registration(self):
        from shiftme.tray import NativeTray
        tray=NativeTray(); tray.start()
        try:
            action,detail=tray.events.get(timeout=15)
            self.assertEqual(action,"ready",detail)
        finally:
            tray.stop()
        self.assertFalse(tray._thread.is_alive())

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires Tk display")
class UILifecycle(unittest.TestCase):
    def test_tray_queue_background_and_safe_pause(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.core import Settings,save_settings,load_settings
        class Tray:
            def __init__(self): self.events=Queue(); self.closed=False
            def start(self): self.events.put(("ready",None))
            def stop(self): self.closed=True
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); save_settings(root,Settings(automatic=True))
            window=tk.Tk(); tray=Tray()
            try:
                app=App(window,root,adapter=lambda _:None,start_timer=False,tray=tray,background=True)
                app.poll_tray()
                self.assertEqual(window.state(),"withdrawn")
                tray.events.put(("open",None)); app.poll_tray()
                self.assertNotEqual(window.state(),"withdrawn")
                app.timevars[0].set("invalid unsaved")
                tray.events.put(("pause",None)); app.poll_tray()
                self.assertFalse(app.settings.automatic)
                self.assertFalse(load_settings(root).automatic)
                tray.events.put(("resume",None)); app.poll_tray()
                self.assertTrue(load_settings(root).automatic)
                app.scheduler.last=("horizon","day")
                tray.events.put(("system-resume",None)); app.poll_tray()
                self.assertIsNone(app.scheduler.last)
                app.pause()
                tray.events.put(("display-change",None)); app.poll_tray()
                self.assertFalse(app.settings.automatic)
                app.hide()
                tray.events.put(("error","fixture unavailable")); app.poll_tray()
                self.assertNotEqual(window.state(),"withdrawn")
                self.assertFalse(app.tray_ready)
                close_app(app); self.assertTrue(tray.closed)
            finally:
                if not app.closing: close_app(app)
                del app,window
                gc.collect()

    def test_native_burst_fences_once_and_paused_batch_never_applies(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from shiftme.core import Settings,save_settings,load_settings
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            save_settings(root,Settings(automatic=True))
            win=tk.Tk()
            app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("Unexpected wallpaper mutation"),start_timer=False)
                # Complete ordinary first-map preview before native notifications.
                from ui_wait import preview as settle_preview
                settle_preview(app)
                epoch=app._wallpaper_epoch
                with patch.object(app.updates,"maybe_auto") as update, patch.object(app,"show_preview") as preview:
                    for event in ("system-resume","system-resume","display-change","session-unlock","display-change"):
                        app.queue_native_reconcile(event)
                    self.assertEqual(app._wallpaper_epoch,epoch+1)
                    self.assertIsNotNone(app._native_after)
                    # No new automatic transaction may start while a batch is pending.
                    with patch.object(app,"_plan_timer") as plan:
                        app.tick()
                        plan.assert_not_called()
                    app.pause()
                    app.flush_native_reconcile()
                    self.assertIsNone(app._native_after)
                    self.assertFalse(app._native_batch.pending)
                    update.assert_called_once_with()
                    # Native changes invalidate the retained frame exactly once,
                    # even when its theme, phase and widget geometry are unchanged.
                    preview.assert_called_once_with(force=True)
                    records=[row["event"] for row in app.journal.events if row["event"].startswith("native-")]
                    self.assertEqual(records,["native-resume","native-session-unlock","native-display-change"])
                    self.assertFalse(load_settings(root).automatic)
                    epoch=app._wallpaper_epoch
                    app.queue_native_reconcile("session-unlock")
                    self.assertEqual(app._wallpaper_epoch,epoch)
                    app.flush_native_reconcile()
                    self.assertFalse(app.settings.automatic)
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_failed_pause_is_safe_and_can_be_saved_later(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from shiftme.core import Settings,save_settings,load_settings
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            save_settings(root,Settings(automatic=True))
            win=tk.Tk(); app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("Paused application changed wallpaper"),start_timer=False)
                with patch("shiftme.__main__.save_settings",side_effect=OSError("temporary failure")):
                    app.pause()
                self.assertFalse(app.settings.automatic)
                self.assertTrue(load_settings(root).automatic)
                self.assertIn("no se guardó",app.status.get())
                app.tick()
                self.assertTrue(app.save())
                self.assertFalse(load_settings(root).automatic)
                self.assertEqual(app._saved_settings,load_settings(root))
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()
