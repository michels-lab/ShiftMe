"""Real isolated hosted Windows API gate, never runs on an owner's desktop."""
import os
import tempfile
import unittest
from pathlib import Path
from shiftme.art import scene
from shiftme.core import PHASES, Controller, Settings, Schedule
from datetime import datetime
from shiftme.windows import get_wallpaper,apply_wallpaper,set_wallpaper

@unittest.skipUnless(os.name=="nt" and os.environ.get("SHIFTME_NATIVE_SMOKE")=="1" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted Windows isolated desktop only")
class NativeWallpaper(unittest.TestCase):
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
                    observed=get_wallpaper()
                    self.assertTrue(observed,"OS returned empty wallpaper")
                    # SPI_GETDESKWALLPAPER can return a transcoded cache path.
                    # Distinguish exact source identity and decoded equivalence.
                    if os.path.normcase(os.path.abspath(observed))!=os.path.normcase(str(path.resolve())):
                        from PIL import Image,ImageChops
                        with Image.open(observed) as current,Image.open(path) as expected:
                            self.assertEqual(current.size,expected.size)
                            difference=ImageChops.difference(current.convert("RGB"),expected.convert("RGB"))
                            self.assertIsNone(difference.getbbox(),"Readback not exact pixel equivalent")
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
                    observed=get_wallpaper()
                    self.assertTrue(observed)
                    if os.path.normcase(os.path.abspath(observed))!=os.path.normcase(str(path.resolve())):
                        with Image.open(observed) as current,Image.open(path) as expected:
                            self.assertEqual(current.size,expected.size)
                            self.assertIsNone(ImageChops.difference(current.convert("RGB"),expected.convert("RGB")).getbbox())
                self.assertNotEqual(applied[0],applied[1])
                self.assertEqual(source.read_bytes(),original)
            finally:
                set_wallpaper(before)
                self.assertEqual(os.path.normcase(get_wallpaper()),os.path.normcase(before))

    def test_actual_desktop_wallpaper_monitor_api(self):
        from shiftme.monitor_wallpaper import native_desktop,topology,MonitorAdapter,restorable,same_path
        with native_desktop() as desktop:
            rows=topology(desktop.monitors())
            self.assertTrue(all(min(m.size)>0 for m in rows))
            status=desktop.status()
            position=desktop.position()
            print("NATIVE_MONITOR_TOPOLOGY",len(rows),"status",status,"position",position,flush=True)
            if status!=1 or position not in (2,3,4):
                self.skipTest("Hosted desktop not in compatible static wallpaper mode")
            try:
                prior,_=restorable(desktop,rows)
            except ValueError as exc:
                self.skipTest(str(exc))
        with tempfile.TemporaryDirectory(prefix="shiftme-monitor-native-") as tmp:
            root=Path(tmp); source=root/"source.bmp"; source.write_bytes(scene("dawn",128,72))
            try:
                plan=MonitorAdapter(root,native_desktop).apply(source,"fit_all")
                with native_desktop() as desktop:
                    self.assertEqual(topology(desktop.monitors()),rows)
                    for device,path in plan.items():
                        self.assertTrue(same_path(desktop.wallpaper(device),str(path)))
                    self.assertEqual(desktop.position(),position)
                print("NATIVE_PER_MONITOR_READBACK_PASS",len(plan),flush=True)
            finally:
                with native_desktop() as desktop:
                    for device,path in prior.items():
                        desktop.set_wallpaper(device,path)
                    for device,path in prior.items():
                        self.assertTrue(same_path(desktop.wallpaper(device),path))
