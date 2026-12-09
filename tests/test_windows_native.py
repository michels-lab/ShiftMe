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
