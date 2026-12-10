"""Automatic generation intent, coalescing and GUI safety-pause precedence."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from threading import Event,get_ident
from time import monotonic,sleep
from unittest.mock import patch
from shiftme.backup_coordinator import BackupCoordinator
from shiftme.core import Settings,save_settings,load_settings

def settle(lane,timeout=10):
    deadline=monotonic()+timeout
    while monotonic()<deadline:
        result=lane.poll()
        if result is not None:
            return result
        sleep(.01)
    raise AssertionError("Backup lane did not settle")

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

    def test_bounded_lock_wait_rechecks_current_state_after_contention(self):
        from threading import Thread
        from shiftme.locking import exclusive,BusyError
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            save_settings(root,Settings(automatic=True))
            entered=Event(); release=Event(); results=[]
            def holder():
                with exclusive(root/"settings.lock"):
                    entered.set()
                    release.wait(5)
            def pause():
                try:
                    results.append(save_settings(root,Settings(),expected=Settings(automatic=True),lock_wait=2))
                except Exception as exc: results.append(exc)
            writer=Thread(target=holder); writer.start()
            worker=None
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(BusyError):
                    save_settings(root,Settings(),lock_wait=.05)
                worker=Thread(target=pause); worker.start()
                release.set()
                worker.join(5)
                self.assertEqual(results,[Settings()])
                self.assertEqual(load_settings(root),Settings())
                with self.assertRaisesRegex(ValueError,"Settings changed"):
                    save_settings(root,Settings(automatic=True),expected=Settings(automatic=True),lock_wait=1)
            finally:
                release.set()
                writer.join(5)
                if worker is not None: worker.join(5)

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
