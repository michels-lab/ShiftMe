"""Production SPI readback and generated-cache regressions with no real desktop writes."""
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
from shiftme.art import scene
from shiftme.core import Controller,Settings
from shiftme.display import DisplayAdapter,CACHE_KEEP
from shiftme.windows import apply_wallpaper,confirm_wallpaper,wallpaper_matches,READBACK_SECONDS
from datetime import datetime

class Clock:
    def __init__(self): self.now=0
    def time(self): return self.now
    def sleep(self,seconds): self.now+=seconds

class VerifiedApply(unittest.TestCase):
    def test_os_path_and_exact_rgb_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); target=root/"target.bmp"; target.write_bytes(scene("dawn",32,18))
            copy=root/"transcoded.png"
            with Image.open(target) as image: image.save(copy)
            different=root/"different.bmp"; different.write_bytes(scene("night",32,18))
            self.assertTrue(wallpaper_matches(target,str(target)))
            self.assertTrue(wallpaper_matches(target,str(copy)))
            self.assertFalse(wallpaper_matches(target,str(different)))
            self.assertFalse(wallpaper_matches(target,""))
            self.assertFalse(wallpaper_matches(target,str(root/"missing")))
    def test_delayed_confirmation_retries_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"target.bmp"; target.write_bytes(scene("dawn",32,18))
            clock=Clock(); reads=[]
            def read():
                reads.append(1)
                if len(reads)==1: raise OSError("transient")
                return "" if len(reads)==2 else str(target)
            confirm_wallpaper(target,readback=read,clock=clock.time,sleep=clock.sleep)
            self.assertEqual(len(reads),3)
            self.assertGreater(clock.now,0)
            self.assertLess(clock.now,READBACK_SECONDS)
    def test_timeout_is_not_success_and_does_not_repeat_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"target.bmp"; target.write_bytes(scene("dawn",32,18))
            clock=Clock()
            with patch("shiftme.windows.get_wallpaper",return_value=""),patch("shiftme.windows.set_wallpaper") as setter,patch("shiftme.windows.time.monotonic",clock.time),patch("shiftme.windows.time.sleep",clock.sleep):
                ctrl=Controller(apply_wallpaper,lambda theme,phase:target)
                with self.assertRaisesRegex(OSError,"did not confirm"):
                    ctrl.tick(Settings(automatic=True),datetime(2026,12,10,6))
                self.assertIsNone(ctrl.last)
                setter.assert_called_once_with(str(target.resolve()))
            self.assertEqual(clock.now,READBACK_SECONDS)
    def test_setter_error_propagates_before_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"target.bmp"; target.write_bytes(scene("dawn",32,18))
            with patch("shiftme.windows.set_wallpaper",side_effect=OSError("fixture")),patch("shiftme.windows.get_wallpaper") as read:
                with self.assertRaisesRegex(OSError,"fixture"):
                    apply_wallpaper(target)
                read.assert_not_called()
    def test_cache_does_not_prune_hash_named_unknown_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/"source.bmp"; source.write_bytes(scene("day",32,18))
            cache=root/"generated"/"display"; cache.mkdir(parents=True)
            unknown=cache/("a"*64+".bmp"); unknown.write_bytes(b"not a managed image")
            os.utime(unknown,(1,1))
            size=[32,18]
            calls=[]
            adapter=DisplayAdapter(root,calls.append,lambda:tuple(size))
            for i in range(CACHE_KEEP+4):
                size[0]=32+i
                adapter.apply(source,"fit")
            self.assertEqual(unknown.read_bytes(),b"not a managed image")
            self.assertTrue(calls[-1].is_file())
            self.assertEqual(source.read_bytes(),scene("day",32,18))
