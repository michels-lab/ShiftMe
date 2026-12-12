"""One lock for validation/publication, one owner for pause/save/repair."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from threading import Event,get_ident
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import create_theme
from shiftme.locking import exclusive,BusyError

class ProfileTransaction(unittest.TestCase):
    def test_validation_holds_the_same_lock_and_cannot_publish_invalid_theme(self):
        from shiftme import library
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Six",{p:scene(p,32,18) for p in PHASES})
            new=Settings(theme=ident,automatic=True)
            actual=library.require_complete
            calls=[]
            def verify(folder,theme):
                with self.assertRaises(BusyError):
                    with exclusive(root/"settings.lock"):
                        self.fail("profile lock was released before validation")
                calls.append(theme)
                actual(folder,theme)
            with patch.object(library,"require_complete",side_effect=verify):
                self.assertEqual(save_settings(root,new,expected=Settings(),validate_theme=True),new)
                self.assertEqual(save_settings(root,new,expected=new,validate_theme=True,write=False),new)
            self.assertEqual(calls,[ident,ident])
            before=(root/"settings.json").read_bytes()
            (root/"themes"/ident/"night.bmp").write_bytes(b"damaged")
            with self.assertRaises(ValueError):
                save_settings(root,new,expected=new,validate_theme=True)
            self.assertEqual((root/"settings.json").read_bytes(),before)
            paused=Settings(theme=ident,automatic=False)
            self.assertEqual(save_settings(root,paused,expected=new),paused)
            self.assertEqual(load_settings(root),paused)
    def test_background_profile_capture_and_foreground_save_serialize(self):
        from threading import Thread
        from shiftme import locking
        from shiftme.snapshots import capture_profile
        from time import monotonic
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            entered,release,attempted,finished=Event(),Event(),Event(),Event()
            errors=[]
            before=Settings()
            after=Settings(automatic=True)
            def snapshot_owner():
                try:
                    with exclusive(root/"settings.lock"):
                        entered.set()
                        if not release.wait(4):
                            raise AssertionError("Fixture release timed out")
                except BaseException as exc:
                    errors.append(exc)
            def foreground():
                attempted.set()
                try:
                    save_settings(root,after,expected=before)
                except BaseException as exc:
                    errors.append(exc)
                finally:
                    finished.set()
            reader=Thread(target=snapshot_owner)
            writer=Thread(target=foreground)
            reader.start()
            try:
                self.assertTrue(entered.wait(2))
                writer.start()
                self.assertTrue(attempted.wait(2))
                self.assertFalse(finished.wait(.15))
                self.assertEqual(load_settings(root),before)
            finally:
                release.set()
                reader.join(6)
                if writer.ident is not None:
                    writer.join(6)
            self.assertFalse(reader.is_alive() or writer.is_alive())
            self.assertEqual(errors,[])
            self.assertEqual(load_settings(root),after)
            self.assertEqual(capture_profile(root).settings,after)
            self.assertEqual(locking._profile_owners,{})

    def test_profile_lane_bounded_wait_and_released_after_exception(self):
        from threading import Thread
        from shiftme import locking
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            errors=[]
            def blocked():
                try:
                    with exclusive(root/"settings.lock"):
                        self.fail("Concurrent transaction entered")
                except BaseException as exc:
                    errors.append(exc)
            with patch.object(locking,"_PROFILE_WAIT_SECONDS",.1):
                with exclusive(root/"settings.lock"):
                    worker=Thread(target=blocked)
                    worker.start()
                    worker.join(3)
                    self.assertFalse(worker.is_alive())
                    self.assertEqual(len(errors),1)
                    self.assertIsInstance(errors[0],BusyError)
                    with self.assertRaises(BusyError):
                        with exclusive(root/"settings.lock"): pass
            with self.assertRaisesRegex(ValueError,"fixture"):
                with exclusive(root/"settings.lock"):
                    raise ValueError("fixture")
            with exclusive(root/"settings.lock"): pass
            self.assertEqual(locking._profile_owners,{})

    def test_readonly_validation_cannot_publish_or_ignore_stale_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); on=Settings(automatic=True)
            with self.assertRaisesRegex(ValueError,"Read-only"):
                save_settings(root,on,expected=Settings(),validate_theme=True,write=False)
            self.assertFalse((root/"settings.json").exists())
            save_settings(root,on)
            with self.assertRaisesRegex(ValueError,"Settings changed"):
                save_settings(root,Settings(),expected=Settings(),validate_theme=True,write=False)

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class ProfileUI(unittest.TestCase):
    def test_pause_during_validation_wins_and_owns_deferred_write(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme import library
        from ui_wait import close
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            entered=Event(); release=Event(); observations=[]
            ident=create_theme(root,"Six",{p:scene(p,32,18) for p in PHASES})
            actual=library.require_complete
            ui=get_ident()
            def verify(folder,theme):
                observations.append(("worker",get_ident()!=ui))
                entered.set()
                if not release.wait(5): raise RuntimeError("Tk blocked")
                actual(folder,theme)
            try:
                app=App(win,root,adapter=lambda p:self.fail("No native writes"),start_timer=False)
                def interrupt():
                    if not entered.is_set():
                        win.after(20,interrupt); return
                    try:
                        app.pause()
                        observations.append(("paused",not app.settings.automatic))
                        app.resume()
                        observations.append(("resume-refused",not app.settings.automatic))
                    finally:
                        release.set()
                win.after(100,interrupt)
                with patch.object(library,"require_complete",side_effect=verify):
                    self.assertFalse(app.commit(Settings(theme=ident,automatic=True)))
                self.assertEqual(observations,[("worker",True),("paused",True),("resume-refused",True)])
                self.assertEqual(load_settings(root),Settings(theme=ident,automatic=False))
                self.assertEqual(app._saved_settings,app.settings)
                self.assertFalse(app._archive_active)
                self.assertIn("pausada",app.status.get())
            finally:
                release.set()
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_tray_pause_is_delivered_inside_resume_worker(self):
        import tkinter as tk
        from queue import Queue
        from shiftme.__main__ import App
        from shiftme import library
        from ui_wait import close,until
        class Tray:
            def __init__(self): self.events=Queue()
            def start(self): self.events.put(("ready",None))
            def stop(self): pass
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            entered=Event(); released=Event(); observations=[]
            actual=library.require_complete
            tray=Tray()
            def verify(folder,theme):
                entered.set()
                if not released.wait(8): raise RuntimeError("Tray pause not dispatched")
                actual(folder,theme)
            try:
                app=App(win,root,adapter=lambda p:self.fail("No wallpaper"),start_timer=False,tray=tray)
                app.poll_tray()
                def send_pause():
                    if not entered.is_set():
                        win.after(20,send_pause); return
                    tray.events.put(("pause",None))
                    def observe():
                        if app._archive_pause:
                            observations.append(not app.settings.automatic)
                            released.set()
                        elif not released.is_set():
                            win.after(20,observe)
                    win.after(20,observe)
                win.after(100,send_pause)
                tray.events.put(("resume",None))
                with patch.object(library,"require_complete",side_effect=verify):
                    app.poll_tray()
                self.assertEqual(observations,[True])
                self.assertFalse(load_settings(root).automatic)
                self.assertFalse(app.settings.automatic)
            finally:
                released.set()
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_periodic_monitor_probe_does_not_block_tk_or_apply_when_paused(self):
        import tkinter as tk
        from contextlib import nullcontext
        from shiftme.__main__ import App
        from shiftme.monitor_wallpaper import Monitor
        from ui_wait import close,until
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            entered=Event(); release=Event(); threads=[]; calls=[]
            class Desktop:
                def monitors(self):
                    threads.append(get_ident())
                    entered.set()
                    if not release.wait(5): raise RuntimeError("Tk blocked by topology")
                    return [Monitor("test",(0,0,128,96))]
            try:
                save_settings(root,Settings(display_mode="fit_all"))
                app=App(win,root,adapter=calls.append,start_timer=False,
                    monitor_backend=lambda:nullcontext(Desktop()))
                ui=get_ident()
                app.tick()
                until(win,entered.is_set)
                app.pause()
                self.assertFalse(app.settings.automatic)
                release.set()
                until(win,lambda:not app._geometry_job.busy)
                self.assertTrue(all(x!=ui for x in threads))
                self.assertEqual(calls,[])
                self.assertIsNone(app.scheduler.last)
            finally:
                release.set()
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()
