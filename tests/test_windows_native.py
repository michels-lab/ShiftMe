"""Real isolated hosted Windows API gate, never runs on an owner's desktop."""
import os
import tempfile
import unittest
from pathlib import Path
from shiftme.art import scene
from shiftme.windows import get_wallpaper,apply_wallpaper,set_wallpaper

@unittest.skipUnless(os.name=="nt" and os.environ.get("SHIFTME_NATIVE_SMOKE")=="1" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted Windows isolated desktop only")
class NativeWallpaper(unittest.TestCase):
    def test_real_two_wallpapers_and_restore(self):
        before=get_wallpaper()
        # Refuse a mutation if the prior nonblank wallpaper is not restorable.
        if before and not Path(before).is_file():
            self.fail("Original wallpaper path is not restorable; refusing mutation")
        with tempfile.TemporaryDirectory(prefix="shiftme-native-") as tmp:
            first,second=[Path(tmp)/(p+".bmp") for p in ("dawn","night")]
            first.write_bytes(scene("dawn",128,72))
            second.write_bytes(scene("night",128,72))
            try:
                for path in (first,second):
                    apply_wallpaper(path)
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
