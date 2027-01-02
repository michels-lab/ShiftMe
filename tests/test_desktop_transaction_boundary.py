"""Regression of shared scheduler, native failure and cache ownership boundaries."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import os

from shiftme.art import scene
from shiftme.core import Settings
from shiftme.desktop_guard import DesktopConflict, local_wallpaper_path, primary_snapshot
from shiftme.display import DisplayAdapter, CACHE_KEEP
from shiftme.monitor_wallpaper import Monitor, restorable, same_path
from shiftme.runtime import RuntimeScheduler, TickPlan
from shiftme.render_cache import CachePreparation, verified_target, prune_after_success
from shiftme.windows import wallpaper_matches


class SchedulerBoundary(TestCase):
    def test_pause_resume_same_phase_rejects_old_success_and_error(self):
        scheduler=RuntimeScheduler()
        now=datetime(2027,1,2,10)
        state=Settings(automatic=True)
        first=scheduler.plan(state,now)
        scheduler.plan(Settings(),now)
        latest=scheduler.plan(state,now)
        self.assertEqual(first,latest)
        self.assertIsNot(first,latest)
        self.assertEqual(scheduler.settle(first).state,"stale")
        self.assertEqual(scheduler.settle(first,DesktopConflict()).state,"stale")
        self.assertIsNone(scheduler.last)
        self.assertEqual(scheduler.settle(latest).state,"applied")
        self.assertEqual(scheduler.settle(latest,OSError()).state,"stale")
        self.assertEqual(scheduler.plan(state,now).state,"unchanged")

    def test_a_b_a_intent_does_not_accept_original_completion(self):
        scheduler=RuntimeScheduler()
        now=datetime(2027,1,2,10)
        state=Settings(automatic=True)
        old=scheduler.plan(state,now)
        intermediate=scheduler.plan(Settings(automatic=True,display_mode="fit"),now)
        latest=scheduler.plan(state,now)
        self.assertEqual(scheduler.settle(old).state,"stale")
        self.assertEqual(scheduler.settle(intermediate).state,"stale")
        self.assertEqual(scheduler.settle(latest).state,"applied")


class PrimaryBoundary(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.old=self.root/"old.bmp"
        self.old.write_bytes(scene("night",32,18))
        self.external=self.root/"external.bmp"
        self.external.write_bytes(scene("dawn",32,18))
        self.selected=str(self.old)
        self.calls=[]
        self.raw=scene("day",32,18)

    def adapter(self,write):
        return DisplayAdapter(self.root,write,lambda:(32,18),readback=lambda:self.selected)

    def test_setter_errors_after_mutation_are_not_retryable(self):
        def setter(path):
            self.calls.append(path)
            self.selected=str(self.external)
            raise OSError("native failure after mutation")
        with self.assertRaises(DesktopConflict) as failure:
            self.adapter(setter).apply_bitmap(self.raw,"system")
        self.assertEqual(len(self.calls),1)
        self.assertTrue(self.calls[0].is_file())
        scheduler=RuntimeScheduler()
        state=Settings(automatic=True)
        now=datetime(2027,1,2,10)
        self.assertEqual(scheduler.settle(scheduler.plan(state,now),failure.exception).state,"conflict")
        self.assertEqual(scheduler.plan(state,now).state,"conflict")
        self.assertEqual(self.selected,str(self.external))

    def test_setter_error_without_mutation_remains_retryable(self):
        def setter(path):
            raise OSError("native failure before mutation")
        with self.assertRaises(OSError) as failure:
            self.adapter(setter).apply_bitmap(self.raw,"system")
        self.assertNotIsInstance(failure.exception,DesktopConflict)
        self.assertEqual(self.selected,str(self.old))

    def test_failed_recheck_after_setter_is_uncertain(self):
        def fail(path):
            raise OSError("native error")
        adapter=self.adapter(fail)
        with patch.object(adapter,"readback",side_effect=[str(self.old),str(self.old),OSError()]):
            with self.assertRaises(DesktopConflict):
                adapter.apply_bitmap(self.raw,"system")

    def test_cache_keeps_previous_even_when_old_and_stops_on_readback_change(self):
        cache=self.root/"generated"/"verified"
        with CachePreparation() as prep:
            paths=[verified_target(cache,scene("dawn",i+20,18),prep,limit=32) for i in range(CACHE_KEEP+4)]
            prep.retain()
        for i,path in enumerate(paths):
            os.utime(path,(i+1,i+1))
        previous=paths[0]
        self.selected=str(previous)
        def setter(path):
            self.selected=str(path)
        current=self.adapter(setter).apply_bitmap(self.raw,"system")
        self.assertTrue(previous.is_file())
        self.assertTrue(current.is_file())
        self.assertLessEqual(len(list(cache.glob("*.bmp"))),CACHE_KEEP)
        with CachePreparation() as prep:
            extra=verified_target(cache,scene("noon",35,19),prep,limit=32)
            prep.retain()
        before=set(cache.glob("*.bmp"))
        prune_after_success(cache,extra,1,validate=lambda:False)
        self.assertEqual(set(cache.glob("*.bmp")),before)


class PathBoundary(TestCase):
    def test_disallow_network_and_device_paths_before_any_file_probe(self):
        values=(r"\\server\share\wall.bmp",r"\\?\UNC\server\share\wall.bmp",
                r"\\.\PhysicalDrive0",r"\\?\GLOBALROOT\Device\wall.bmp","C:relative.bmp")
        with patch("shiftme.desktop_guard.file_stamp",side_effect=AssertionError("remote probe")), \
             patch("shiftme.monitor_wallpaper.os.path.samefile",side_effect=AssertionError("remote probe")), \
             patch("shiftme.windows.os.path.samefile",side_effect=AssertionError("remote probe")), \
             patch("shiftme.monitor_wallpaper.Path.is_file",side_effect=AssertionError("remote probe")):
            for value in values:
                with self.subTest(value=value):
                    self.assertFalse(local_wallpaper_path(value))
                    self.assertIsNone(primary_snapshot(lambda:value)[1])
                    self.assertFalse(same_path(value,value))
                    self.assertFalse(wallpaper_matches(Path("expected.bmp"),value))
                    class Desktop:
                        def status(self): return 1
                        def position(self): return 4
                        def wallpaper(self,device): return value
                    with self.assertRaisesRegex(ValueError,"not restorable"):
                        restorable(Desktop(),[Monitor("monitor",(0,0,32,18))])
        self.assertTrue(local_wallpaper_path(r"C:\wall.bmp"))
        self.assertTrue(local_wallpaper_path(r"\\?\C:\wall.bmp"))
