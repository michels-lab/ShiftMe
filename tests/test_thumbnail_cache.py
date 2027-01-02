import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shiftme.art import scene, preview_ppm, verified_file_preview_ppm
from hashlib import sha256
from PIL import Image, ImageDraw
from shiftme.core import PHASES, bmp_info
from shiftme.library import create_theme
from shiftme.thumbnail_cache import preview_source, warm_phase, SIDE, HEIGHT, SMALL_SIDE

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
            with patch("shiftme.thumbnail_cache.verified_file_preview_ppm",side_effect=AssertionError("warm cache must not read full source")):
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


    def test_size_tiers_and_all_six_phases_reuse_from_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            images={phase:scene(phase,64,36) for phase in PHASES}
            images["day"]=scene("day",800,450)
            ident=create_theme(root,"Six",images)
            for phase in PHASES:
                self.assertTrue(warm_phase(root,ident,phase,lambda:None,side=SMALL_SIDE))
            with patch("shiftme.thumbnail_cache.verified_file_preview_ppm",side_effect=AssertionError("cold read")):
                for phase in PHASES:
                    small=preview_source(root,ident,phase,side=SMALL_SIDE)
                    self.assertLessEqual(max(bmp_info(small)[:2]),SMALL_SIDE)
            self.assertEqual(bmp_info(preview_source(root,ident,"day",side=SIDE))[:2],(800,450))
            self.assertEqual(len(list((root/"generated"/"thumbnails").glob("*.thumb"))),7)
            self.assertFalse(warm_phase(root,"horizon","day",lambda:None,side=SMALL_SIDE))

    def test_large_stream_matches_existing_kernel_and_checks_exact_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"odd.bmp"
            with Image.new("RGB",(2049,1025),"red") as image:
                draw=ImageDraw.Draw(image)
                draw.rectangle((0,0,2048,511),fill="blue")
                draw.rectangle((1024,0,2048,1024),fill="green")
                image.save(path,format="BMP")
            raw=path.read_bytes()
            expected=preview_ppm(raw,331,211)
            digest=sha256(raw).hexdigest()
            self.assertEqual(verified_file_preview_ppm(path,digest,331,211),expected)
            with self.assertRaisesRegex(ValueError,"integrity mismatch"):
                verified_file_preview_ppm(path,"0"*64,331,211)
            from shiftme.wallpaper_engine import OperationCancelled
            calls=[]
            def cancel():
                calls.append(1)
                if len(calls)>3:
                    raise OperationCancelled()
            with self.assertRaises(OperationCancelled):
                verified_file_preview_ppm(path,digest,331,211,cancel)
            self.assertEqual(path.read_bytes(),raw)


    def test_capacity_evicts_only_verified_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Six",{phase:scene(phase,64,36) for phase in PHASES})
            with patch("shiftme.thumbnail_cache.KEEP",2):
                for phase in PHASES:
                    raw=preview_source(root,ident,phase,side=SMALL_SIDE)
                    self.assertEqual(bmp_info(raw)[:2],(64,36))
                    self.assertLessEqual(len(list((root/"generated"/"thumbnails").glob("*.thumb"))),2)
                with patch("shiftme.thumbnail_cache.verified_file_preview_ppm",
                           side_effect=AssertionError("latest thumbnail should be warm")):
                    preview_source(root,ident,PHASES[-1],side=SMALL_SIDE)

    def test_corrupt_slots_do_not_grow_cache_or_delete_unknown_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Six",{phase:scene(phase,64,36) for phase in PHASES})
            cache=root/"generated"/"thumbnails"
            cache.mkdir(parents=True)
            corrupt={cache/("0"*64+".thumb"):b"unknown bytes",
                     cache/("1"*64+".thumb"):b"corrupt bytes"}
            for path,data in corrupt.items():
                path.write_bytes(data)
            with patch("shiftme.thumbnail_cache.KEEP",2):
                raw=preview_source(root,ident,"day",side=SMALL_SIDE)
                self.assertEqual(bmp_info(raw)[:2],(64,36))
            self.assertEqual({p:p.read_bytes() for p in cache.iterdir()},corrupt)

    def test_oversized_cache_rebuilds_without_accepting_bad_payload(self):
        from shiftme.thumbnail_cache import MAX_BYTES
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Six",{phase:scene(phase,64,36) for phase in PHASES})
            first=preview_source(root,ident,"day",side=SMALL_SIDE)
            path=next((root/"generated"/"thumbnails").glob("*.thumb"))
            with path.open("ab") as handle:
                handle.truncate(MAX_BYTES+1024)
            self.assertEqual(preview_source(root,ident,"day",side=SMALL_SIDE),first)
            self.assertLess(path.stat().st_size,MAX_BYTES)
