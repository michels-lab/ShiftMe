import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES, bmp_info
from shiftme.library import create_theme
from shiftme.thumbnail_cache import preview_source, SIDE, HEIGHT

class ThumbnailCacheTests(unittest.TestCase):
    def test_warm_preview_avoids_original_decode_and_rebuilds_corrupt_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Six",{phase:scene(phase,64,36) for phase in PHASES})
            first=preview_source(root,ident,"day")
            self.assertEqual(bmp_info(first)[:2],(64,36))
            cache=root/"generated"/"thumbnails"
            files=list(cache.glob("*.thumb"))
            self.assertEqual(len(files),1)
            with patch("shiftme.thumbnail_cache.verified_image",side_effect=AssertionError("warm cache must not decode source")):
                self.assertEqual(preview_source(root,ident,"day"),first)
            files[0].write_bytes(b"broken")
            self.assertEqual(preview_source(root,ident,"day"),first)
            self.assertGreater(files[0].stat().st_size,6)
            self.assertLessEqual(bmp_info(first)[0],SIDE)
            self.assertLessEqual(bmp_info(first)[1],HEIGHT)

    def test_changed_or_missing_source_never_serves_old_thumbnail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Six",{phase:scene(phase,64,36) for phase in PHASES})
            preview_source(root,ident,"day")
            source=root/"themes"/ident/"day.bmp"
            source.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                preview_source(root,ident,"day")
            source.unlink()
            with self.assertRaises(ValueError):
                preview_source(root,ident,"day")
