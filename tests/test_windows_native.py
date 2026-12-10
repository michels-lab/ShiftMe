"""Real isolated hosted Windows API gate, never runs on an owner's desktop."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from shiftme.art import scene
from shiftme.core import PHASES, Controller, Settings, Schedule
from datetime import datetime
from shiftme.windows import get_wallpaper,apply_wallpaper,set_wallpaper

@unittest.skipUnless(os.name=="nt" and os.environ.get("SHIFTME_NATIVE_SMOKE")=="1" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted Windows isolated desktop only")
class NativeWallpaper(unittest.TestCase):
    def assert_readback(self,expected):
        # Windows may publish its transcoded cache asynchronously. Require the
        # same strict source path or exact RGB pixel equality, within a bound.
        from PIL import Image,ImageChops
        deadline=time.monotonic()+5
        observed=""
        while True:
            observed=get_wallpaper()
            if observed and os.path.normcase(os.path.abspath(observed))==os.path.normcase(str(expected.resolve())):
                return
            try:
                if observed:
                    with Image.open(observed) as current,Image.open(expected) as source:
                        if current.size==source.size and ImageChops.difference(current.convert("RGB"),source.convert("RGB")).getbbox() is None:
                            return
            except OSError:
                pass
            if time.monotonic()>=deadline:
                self.fail("Windows readback did not reach exact expected pixels within 5 seconds")
            time.sleep(.1)

    def test_real_six_scheduled_wallpapers_and_restore(self):
        before=get_wallpaper()
        # Refuse a mutation if the prior nonblank wallpaper is not restorable.
        if before and not Path(before).is_file():
            self.fail("Original wallpaper path is not restorable; refusing mutation")
        with tempfile.TemporaryDirectory(prefix="shiftme-native-") as tmp:
            paths={phase:Path(tmp)/(phase+".bmp") for phase in PHASES}
            for phase,path in paths.items():
                path.write_bytes(scene(phase,128,72))
            self.assertEqual(len({p.read_bytes() for p in paths.values()}),6)
            controller=Controller(apply_wallpaper,lambda _theme,phase:paths[phase])
            settings=Settings(automatic=True)
            try:
                for phase,start in zip(PHASES,Schedule().times):
                    hour,minute=map(int,start.split(":"))
                    path=paths[phase]
                    self.assertTrue(controller.tick(settings,datetime(2026,12,9,hour,minute)))
                    self.assertEqual(controller.last,("horizon",phase))
                    self.assert_readback(path)
            finally:
                set_wallpaper(before)
                after=get_wallpaper()
                self.assertEqual(os.path.normcase(after),os.path.normcase(before),"Original desktop not restored")

    def test_adapted_fit_fill_actual_wallpaper_and_restore(self):
        from shiftme.display import DisplayAdapter,render
        from shiftme.core import bmp_info
        from shiftme.windows import primary_display_size
        self.assertTrue(all(n>0 for n in primary_display_size()))
        from PIL import Image,ImageChops
        before=get_wallpaper()
        if before and not Path(before).is_file():
            self.fail("Original wallpaper path is not restorable; refusing mutation")
        with tempfile.TemporaryDirectory(prefix="shiftme-adapt-native-") as tmp:
            root=Path(tmp); source=root/"source.bmp"
            original=scene("dawn",128,72); source.write_bytes(original)
            applied=[]
            def mutate(path):
                apply_wallpaper(path)
                applied.append(path)
            adapter=DisplayAdapter(root,mutate,lambda:(144,256))
            try:
                for mode in ("fit","fill"):
                    adapter.apply(source,mode)
                    path=applied[-1]
                    self.assertEqual(path.read_bytes(),render(original,(144,256),mode))
                    self.assertEqual(bmp_info(path.read_bytes())[:2],(144,256))
                    self.assert_readback(path)
                self.assertNotEqual(applied[0],applied[1])
                self.assertEqual(source.read_bytes(),original)
            finally:
                set_wallpaper(before)
                self.assertEqual(os.path.normcase(get_wallpaper()),os.path.normcase(before))

