"""A conflicting desktop selection must survive later scheduler ticks."""
from contextlib import nullcontext
from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import gc
import os
import unittest

from shiftme.art import scene
from shiftme.core import Settings,load_settings,save_settings
from shiftme.desktop_guard import DesktopConflict,PreparationConflict,primary_snapshot
from shiftme.display import DisplayAdapter
from shiftme.monitor_wallpaper import Monitor,MonitorAdapter
from shiftme.runtime import RuntimeScheduler,TickPlan
from shiftme.wallpaper_engine import ApplyRequest,MutationGate,apply_request
from test_monitor_wallpaper import Desktop


class ConflictTests(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        self.old=self.root/"before.bmp"
        self.old.write_bytes(scene("night",32,18))
        self.new=self.root/"chosen.bmp"
        self.new.write_bytes(scene("day",32,18))
        self.desktop=Desktop(self.old)
        self.desktop.rows=[Monitor("left",(-32,0,0,18)),Monitor("right",(0,0,18,32))]
        self.monitor=MonitorAdapter(self.root,lambda:nullcontext(self.desktop))
        self.calls=[]
        self.display=DisplayAdapter(self.root,self.calls.append,lambda:(32,18),
            readback=lambda:self.desktop.paths["left"])

    def test_all_modes_capture_before_decoding(self):
        def select(*args):
            self.desktop.paths["left"]=str(self.new)
            return scene("day",32,18)
        for mode in ("system","fit","fill","fit_all","fill_all"):
            with self.subTest(mode=mode),patch("shiftme.wallpaper_engine.verified_source",select):
                self.desktop.paths["left"]=str(self.old)
                state=Settings(display_mode=mode)
                save_settings(self.root,state)
                with self.assertRaises(DesktopConflict):
                    apply_request(self.root,self.display,self.monitor,
                        ApplyRequest(state,"day",state),MutationGate())
                self.assertEqual(self.desktop.paths["left"],str(self.new))
                self.assertEqual(self.calls+self.desktop.calls,[])
                self.assertFalse(list((self.root/"generated").rglob("*.bmp")))

    def test_same_path_replaced_at_boundary(self):
        with self.assertRaises(DesktopConflict):
            self.display.apply_bitmap(scene("day",32,18),"fit",
                before_apply=lambda:self.new.replace(self.old))
        self.assertFalse(self.calls)

    def test_blank_desktop_still_supported(self):
        self.desktop.paths["left"]=""
        self.display.apply_bitmap(scene("day",32,18),"system")
        self.assertEqual(len(self.calls),1)

    def test_network_selection_is_not_opened(self):
        with patch("shiftme.desktop_guard.file_stamp",side_effect=AssertionError):
            self.assertIsNone(primary_snapshot(lambda:"//host/share/a.bmp")[1])

    def test_missing_second_readback_is_not_a_blind_write(self):
        with patch.object(self.display,"readback",side_effect=[str(self.old),OSError()]):
            with self.assertRaises(DesktopConflict):
                self.display.apply_bitmap(scene("day",32,18),"fill")
        self.assertFalse(self.calls)

    def test_native_failure_plus_external_change_is_not_transient(self):
        def fail(device,path):
            if path!=str(self.old):
                self.desktop.paths["right"]=str(self.new)
                return True
        self.desktop.fail=fail
        with self.assertRaises(DesktopConflict):
            self.monitor.apply_bitmap(scene("day",32,18),"fit_all")
        self.assertEqual(self.desktop.paths["right"],str(self.new))

    def test_ordinary_failure_with_full_restoration_can_retry(self):
        self.desktop.fail=lambda device,path:path!=str(self.old)
        with self.assertRaises(OSError) as exc:
            self.monitor.apply_bitmap(scene("day",32,18),"fit_all")
        self.assertNotIsInstance(exc.exception,DesktopConflict)
        self.assertEqual(set(self.desktop.paths.values()),{str(self.old)})

    def test_conflict_survives_clock_jump_phase_change_and_retry_deadline(self):
        now=datetime(2026,12,17,10)
        state=Settings(automatic=True)
        for error in (DesktopConflict(),PreparationConflict()):
            scheduler=RuntimeScheduler()
            plan=scheduler.plan(state,now)
            self.assertEqual(scheduler.settle(plan,error).state,"conflict")
            self.assertIsNone(scheduler.deadline)
            for delay in (20,120,600,36000):
                self.assertEqual(scheduler.plan(state,now+timedelta(seconds=delay)).state,"conflict")
            scheduler.plan(Settings(),now)
            self.assertIsInstance(scheduler.plan(state,now),TickPlan)


@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class ConflictUI(unittest.TestCase):
    def test_timer_conflict_persists_pause_and_resume_is_explicit(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import preview,wallpaper,close
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            state=Settings(automatic=True,display_mode="fit_all")
            save_settings(root,state)
            old=root/"old.bmp"
            old.write_bytes(scene("night",32,18))
            external=root/"external.bmp"
            external.write_bytes(scene("day",32,18))
            desktop=Desktop(old)
            desktop.rows=[Monitor("left",(-32,0,0,18)),Monitor("right",(0,0,18,32))]
            def interfere(device,path):
                if device=="left" and path!=str(old):
                    desktop.paths["right"]=str(external)
            desktop.fail=interfere
            win=tk.Tk()
            app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("unexpected primary"),
                    monitor_backend=lambda:nullcontext(desktop),start_timer=False)
                preview(app)
                app._plan_timer(datetime.now())
                self.assertIn("Aplicando",win.title())
                wallpaper(app)
                self.assertEqual(win.title(),"ShiftMe")
                self.assertFalse(app.settings.automatic)
                self.assertFalse(app.enabled.get())
                self.assertFalse(load_settings(root).automatic)
                self.assertIn("Revisa",app.status.get())
                self.assertEqual(desktop.paths["right"],str(external))
                self.assertEqual([d for d,_ in desktop.calls],["left","left"])
                app.reconcile_display()
                app._plan_timer(datetime.now()+timedelta(hours=12))
                self.assertFalse(app._apply_job.busy)
                events=[row["event"] for row in app.journal.events]
                self.assertIn("desktop-conflict",events)
                self.assertNotIn("timer-retry",events)
                desktop.fail=None
                app.resume()
                self.assertTrue(load_settings(root).automatic)
                app._plan_timer(datetime.now())
                self.assertIn("Aplicando",win.title())
                wallpaper(app)
                self.assertEqual(win.title(),"ShiftMe")
                self.assertEqual([d for d,_ in desktop.calls][-2:],["left","right"])
            finally:
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()
