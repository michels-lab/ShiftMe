"""Regression for full library verification without full-file allocations."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES
from shiftme import library
from shiftme.wallpaper_engine import OperationCancelled

class StreamCollectionVerification(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.images={p:scene(p,64,36) for p in PHASES}
        self.ident=library.create_theme(self.root,"Six",self.images)
        self.folder=library.theme_dir(self.root,self.ident)

    def test_gallery_streams_all_and_activation_retains_only_selected(self):
        with patch("shiftme.library.read_bounded",wraps=library.read_bounded) as read:
            self.assertEqual(library.gallery_snapshot(self.root).damaged,())
            self.assertEqual([Path(c.args[0]).name for c in read.call_args_list],["manifest.json"])
        with patch("shiftme.library.read_bounded",wraps=library.read_bounded) as read:
            self.assertEqual(library.activation_bitmap(self.root,self.ident,"day"),self.images["day"])
            self.assertEqual([Path(c.args[0]).name for c in read.call_args_list],
                             ["manifest.json","day.bmp","manifest.json"])
        self.assertEqual(library.originals(self.root,self.ident),("Six",self.images))

    def test_other_phase_corruption_still_blocks_activation(self):
        for name in ("night.bmp","night.original"):
            path=self.folder/name
            before=path.read_bytes()
            with self.subTest(name=name):
                path.write_bytes(before[:-1]+bytes([before[-1]^1]))
                with self.assertRaisesRegex(ValueError,"integrity mismatch"):
                    library.activation_bitmap(self.root,self.ident,"day")
                self.assertEqual(library.gallery_snapshot(self.root).damaged,(self.ident,))
                path.write_bytes(before)

    def test_hash_consistent_bad_bitmap_header_still_rejected(self):
        path=self.folder/"night.bmp"
        data=b"XX"+path.read_bytes()[2:]
        path.write_bytes(data)
        marker=self.folder/"manifest.json"
        meta=json.loads(marker.read_text())
        meta["images"]["night"]["bmp_sha256"]=hashlib.sha256(data).hexdigest()
        marker.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError,"bounded BMP"):
            library.activation_bitmap(self.root,self.ident,"day")

    def test_stream_checks_between_blocks_and_never_changes_files(self):
        path=self.folder/"night.original"
        data=b"x"*(3*library.VERIFY_BLOCK+17)
        path.write_bytes(data)
        meta=library.manifest_metadata(self.folder)
        meta["images"]["night"]["original_sha256"]=hashlib.sha256(data).hexdigest()
        calls=[]
        def cancel():
            calls.append(1)
            if len(calls)==3:
                raise OperationCancelled()
        with self.assertRaises(OperationCancelled):
            library.verify_image_stream(self.folder,meta,"night",".original",cancel)
        self.assertEqual(path.read_bytes(),data)
        library.verify_image_stream(self.folder,meta,"night",".original")

    def test_stream_rejects_oversized_original(self):
        path=self.folder/"night.original"
        path.write_bytes(b"x"*1025)
        meta=library.manifest_metadata(self.folder)
        with patch("shiftme.library.MAX_IMAGE",1024):
            with self.assertRaisesRegex(ValueError,"oversized"):
                library.verify_image_stream(self.folder,meta,"night",".original")


    def test_gallery_cancellation_is_not_misreported_as_corruption(self):
        from shiftme.archive_preview import PreviewCancelled
        calls=[]
        def progress(*args):
            calls.append(args)
            if len(calls)==6:
                raise PreviewCancelled("cancelled")
        before={p.name:p.read_bytes() for p in self.folder.iterdir()}
        with self.assertRaises(PreviewCancelled):
            library.gallery_snapshot(self.root,progress)
        self.assertEqual({p.name:p.read_bytes() for p in self.folder.iterdir()},before)
        self.assertEqual(library.gallery_snapshot(self.root).damaged,())

    def test_startup_active_verification_is_cancellable_between_reads(self):
        from shiftme.archive_preview import PreviewCancelled
        from shiftme.core import Settings,save_settings
        from shiftme.__main__ import startup_profile
        save_settings(self.root,Settings(theme=self.ident))
        calls=[]
        def progress(label,done,total):
            if label=="Comprobando colección activa":
                calls.append(1)
                if len(calls)==5:
                    raise PreviewCancelled("cancelled")
        before=(self.root/"settings.json").read_bytes()
        with self.assertRaises(PreviewCancelled):
            startup_profile(self.root,progress)
        self.assertEqual((self.root/"settings.json").read_bytes(),before)
