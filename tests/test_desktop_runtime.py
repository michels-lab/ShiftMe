import tempfile
import time
import unittest
from dataclasses import replace
from datetime import datetime,timedelta
from pathlib import Path
from threading import Event
from shiftme.core import Settings,save_settings,load_settings
from shiftme.desktop_runtime import DesktopRuntime
from shiftme.desktop_guard import DesktopConflict

class DesktopRuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.settings=Settings(automatic=True)
        save_settings(self.root,self.settings)
        self.now=datetime(2027,1,2,10)
        self.steady=0
        self.applied=[]
        self.backups=[]

    def runtime(self,operation=None):
        def apply(root,display,monitor,request,gate,*,wall):
            gate.check();gate.begin()
            self.applied.append(request.phase)
        return DesktopRuntime(self.root,self.settings,None,wall=lambda:self.now,
                              steady=lambda:self.steady,operation=operation or apply,
                              backup_requested=lambda:self.backups.append(1))

    def settle(self,runtime):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            result=runtime.poll()
            if result is not None:return result
            time.sleep(.005)
        self.fail("Worker did not settle")

    def test_scheduler_is_independent_of_any_window(self):
        runtime=self.runtime()
        self.assertEqual(runtime.tick().state,"submitted")
        self.assertEqual(self.settle(runtime).state,"applied")
        self.assertEqual(runtime.tick().state,"unchanged")
        self.now+=timedelta(hours=2);self.steady+=7200
        self.assertEqual(runtime.tick().state,"submitted")
        self.assertEqual(self.settle(runtime).state,"reconciled")
        self.assertEqual(self.applied,["day","noon"])
        runtime.native_reconcile()
        self.assertEqual(runtime.tick().state,"submitted")
        self.settle(runtime)
        self.assertEqual(self.applied,["day","noon","noon"])

    def test_pause_cancels_preparation_before_native_mutation(self):
        entered,release=Event(),Event()
        def apply(root,display,monitor,request,gate,*,wall):
            entered.set()
            if not release.wait(3):raise RuntimeError("Fixture timeout")
            gate.begin()
            self.applied.append(request.phase)
        runtime=self.runtime(apply)
        try:
            self.assertEqual(runtime.tick().state,"submitted")
            self.assertTrue(entered.wait(2))
            self.assertEqual(runtime.pause().state,"paused")
            self.assertFalse(load_settings(self.root).automatic)
        finally:
            release.set()
            self.assertEqual(self.settle(runtime).state,"stale")
        self.assertEqual(runtime.tick().state,"paused")
        self.assertEqual(self.applied,[])
        self.assertEqual(self.backups,[1])

    def test_pause_after_first_native_write_reports_real_completion(self):
        entered,release=Event(),Event()
        def apply(root,display,monitor,request,gate,*,wall):
            gate.begin();entered.set()
            if not release.wait(3):raise RuntimeError("Fixture timeout")
            self.applied.append(request.phase)
        runtime=self.runtime(apply)
        try:
            runtime.tick()
            self.assertTrue(entered.wait(2))
            self.assertEqual(runtime.pause().state,"paused")
        finally:
            release.set()
            self.assertEqual(self.settle(runtime).state,"stale-mutated")
        self.assertEqual(runtime.tick().state,"paused")
        self.assertEqual(self.applied,["day"])

    def test_external_desktop_conflict_stops_persisted_automation(self):
        def apply(*args,**kwargs):raise DesktopConflict("fixture")
        runtime=self.runtime(apply)
        runtime.tick()
        self.assertEqual(self.settle(runtime).state,"conflict")
        self.assertFalse(load_settings(self.root).automatic)
        self.assertEqual(runtime.tick().state,"paused")

    def test_external_profile_change_is_not_overwritten(self):
        runtime=self.runtime()
        external=replace(self.settings,display_mode="fit")
        save_settings(self.root,external)
        self.assertEqual(runtime.tick().state,"profile-conflict")
        self.assertEqual(load_settings(self.root),external)
        self.assertEqual(self.applied,[])
        self.assertFalse(runtime.settings.automatic)

    def test_resume_is_explicit_and_close_cannot_submit(self):
        runtime=self.runtime()
        runtime.pause()
        self.assertEqual(runtime.resume().state,"resumed")
        self.assertTrue(load_settings(self.root).automatic)
        runtime.begin_close()
        self.assertEqual(runtime.tick().state,"closing")
        self.assertEqual(self.applied,[])


    def test_external_profile_change_drains_cancelled_worker(self):
        entered,release=Event(),Event()
        def apply(root,display,monitor,request,gate,*,wall):
            entered.set()
            if not release.wait(3):raise RuntimeError("Fixture timeout")
            gate.begin()
            self.applied.append(request.phase)
        runtime=self.runtime(apply)
        try:
            runtime.tick()
            self.assertTrue(entered.wait(2))
            external=replace(self.settings,display_mode="fit")
            save_settings(self.root,external)
            self.assertEqual(runtime.tick().state,"profile-conflict")
        finally:
            release.set()
            deadline=time.monotonic()+3
            while runtime.busy and time.monotonic()<deadline:
                runtime.tick();time.sleep(.005)
        self.assertFalse(runtime.busy)
        self.assertEqual(load_settings(self.root),external)
        self.assertEqual(self.applied,[])
        self.assertEqual(runtime.tick().state,"profile-conflict")
