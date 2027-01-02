"""Automatic generation intent, coalescing and GUI safety-pause precedence."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from threading import Event,get_ident
from time import monotonic,sleep
from unittest.mock import patch
from shiftme.backup_coordinator import BackupCoordinator,ProgressPresentation
from shiftme.core import Settings,save_settings,load_settings

def settle(lane,timeout=10):
    deadline=monotonic()+timeout
    while monotonic()<deadline:
        result=lane.poll()
        if result is not None:
            return result
        sleep(.01)
    raise AssertionError("Backup lane did not settle")

class ProgressPresentationTests(unittest.TestCase):
    def test_duplicate_progress_never_rewrites_ui(self):
        now=[0.]
        view=ProgressPresentation(clock=lambda:now[0])
        self.assertEqual(view.offer("step 1"),"step 1")
        for _ in range(100):
            now[0]+=.04
            self.assertIsNone(view.offer("step 1"))
        self.assertEqual(view.offer("step 2"),"step 2")

    def test_rapid_progress_coalesces_to_latest_sample_and_reset_is_immediate(self):
        now=[0.]
        view=ProgressPresentation(clock=lambda:now[0])
        presented=[]
        for i in range(100):
            now[0]=i*.04
            value=view.offer(str(i))
            if value is not None:
                presented.append(value)
        self.assertLessEqual(len(presented),17)
        self.assertGreaterEqual(int(presented[-1]),93)
        view.reset()
        self.assertEqual(view.offer("new generation"),"new generation")


class BackupLane(unittest.TestCase):
    def test_coalesces_requests_and_reports_each_real_terminal_result(self):
        entered=Event(); release=Event(); calls=[]
        def work(progress):
            calls.append(get_ident())
            entered.set()
            if not release.wait(5): raise RuntimeError("fixture timeout")
            progress("Verified",1,1)
            return 2,0
        lane=BackupCoordinator(work)
        lane.request()
        self.assertTrue(lane.start())
        try:
            self.assertTrue(entered.wait(5))
            for _ in range(25): lane.request()
            self.assertFalse(lane.start())
            self.assertTrue(lane.pending)
        finally:
            release.set()
        first=settle(lane)
        self.assertTrue(first.success)
        self.assertEqual(first.revision,1)
        self.assertEqual(lane.requested,26)
        self.assertTrue(lane.start())
        last=settle(lane)
        self.assertEqual(last.revision,26)
        self.assertEqual(last.value,(2,0))
        self.assertEqual(len(calls),2)
        self.assertTrue(all(x!=get_ident() for x in calls))
        self.assertFalse(lane.outstanding)

    def test_failure_does_not_retry_forever(self):
        def fail(_): raise OSError("disk full")
        lane=BackupCoordinator(fail)
        lane.request(); lane.start()
        result=settle(lane)
        self.assertFalse(result.success)
        self.assertIn("disk full",str(result.value))
        self.assertFalse(lane.outstanding)
        self.assertFalse(lane.start())

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class BackupUI(unittest.TestCase):
    def test_pause_persists_while_backup_reads_and_exit_waits_latest(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.snapshots import create_generation,inventory
        from shiftme.full_backup import write_verified_library
        from ui_wait import close,until
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            entered=Event(); release=Event(); calls=[]
            def write(*args,**kwargs):
                if not entered.is_set():
                    entered.set()
                    if not release.wait(8): raise RuntimeError("Tk blocked by backup")
                return write_verified_library(*args,**kwargs)
            try:
                # No startup backup: the first change requests a real writer.
                app=App(win,root,adapter=lambda _:self.fail("No wallpaper mutation"),start_timer=False)
                with patch("shiftme.snapshots.write_verified_library",side_effect=write):
                    app.resume()
                    until(win,entered.is_set)
                    self.assertFalse(app._archive_active)
                    self.assertTrue(load_settings(root).automatic)
                    app.pause()
                    self.assertFalse(load_settings(root).automatic)
                    self.assertFalse(app.settings.automatic)
                    self.assertTrue(app._backup_lane.pending)
                    app.quit()
                    self.assertFalse(app.closing)
                    release.set()
                    until(win,lambda:app.closing,timeout=25)
                valid,damaged=inventory(root)
                self.assertEqual((len(valid),len(damaged)),(2,0))
                self.assertTrue(all(not item.settings.automatic for item in valid))
            finally:
                release.set()
                if app is not None and not app.closing: close(app)
                elif app is None: win.destroy()
                del app,win
                gc.collect()


    def test_foreground_first_frame_precedes_slow_automatic_backup(self):
        import tkinter as tk
        from shiftme.__main__ import App,startup_profile
        from shiftme.art import scene
        from shiftme.core import PHASES
        from shiftme.library import create_theme,gallery_snapshot
        from shiftme.wallpaper_engine import render_preview,MutationGate
        from shiftme.snapshots import create_generation,inventory
        from ui_wait import close,until
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            win.withdraw()
            ident=create_theme(root,"Six",{p:scene(p,64,36) for p in PHASES})
            save_settings(root,Settings(theme=ident))
            verified=startup_profile(root)
            gallery=gallery_snapshot(root)
            entered=Event(); release=Event(); calls=[]
            def slow(root,*,progress=None):
                calls.append(get_ident())
                entered.set()
                if not release.wait(10):
                    raise RuntimeError("fixture timeout")
                return create_generation(root,progress=progress)
            try:
                with patch("shiftme.__main__.create_generation",side_effect=slow):
                    app=App(win,root,adapter=lambda _:self.fail("No wallpaper mutation"),
                            start_timer=False,startup_preparing=True,
                            verified_settings=verified,initial_gallery=gallery)
                    self.assertTrue(app._startup_backup_deferred)
                    self.assertFalse(app._backup_lane.outstanding)
                    request=app.prepare_startup_surface()
                    app.start_runtime()
                    self.assertFalse(app._runtime_started)
                    self.assertFalse(entered.is_set())
                    frame=render_preview(root,request,MutationGate())
                    app.reveal_startup_surface(request,frame)
                    self.assertFalse(entered.is_set())
                    self.assertIsNotNone(app.photo)
                    app.start_runtime()
                    until(win,entered.is_set)
                    app.start_runtime()
                    self.assertEqual(len(calls),1)
                    self.assertNotEqual(calls[0],get_ident())
                    # Real UI stays usable while the generation is blocked.
                    app.show_page("schedule")
                    until(win,lambda:app.controls.winfo_ismapped())
                    app.show_page("home")
                    until(win,lambda:app.hero.winfo_ismapped())
                    self.assertTrue(app._backup_lane.busy)
                    app.quit()
                    self.assertFalse(app.closing)
                    release.set()
                    until(win,lambda:app.closing,timeout=25)
                valid,damaged=inventory(root)
                self.assertEqual((len(valid),len(damaged)),(2,0))
                self.assertTrue(all(g.settings==verified for g in valid))
            finally:
                release.set()
                if app is not None and not app.closing:close(app)
                elif app is None:win.destroy()
                del app,win
                gc.collect()

    def test_cancel_before_reveal_never_starts_deferred_generation(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.library import gallery_snapshot
        from ui_wait import close
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            win.withdraw()
            save_settings(root,Settings())
            try:
                with patch("shiftme.__main__.create_generation",side_effect=AssertionError("early backup")) as backup:
                    app=App(win,root,adapter=lambda _:self.fail("No wallpaper mutation"),
                            start_timer=False,startup_preparing=True,
                            verified_settings=Settings(),initial_gallery=gallery_snapshot(root))
                    self.assertTrue(app._startup_backup_deferred)
                    app.quit()
                    self.assertTrue(app.closing)
                    backup.assert_not_called()
            finally:
                if app is not None and not app.closing:close(app)
                elif app is None:win.destroy()
                del app,win
                gc.collect()
