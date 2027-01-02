"""Full snapshot writers do not retain all six originals in memory."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings
from shiftme.library import create_theme,theme_dir,durable_original_items
from shiftme.full_backup import (write_verified_library,inspect_library,verified_source_identity,
                                 content_identity)

class BackupStreaming(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"profile"
        self.root.mkdir()
        self.dest=Path(tmp.name)/"full.shiftmelibrary"
        self.images={p:scene(p,96,54) for p in PHASES}
        self.ident=create_theme(self.root,"Six",self.images)
        self.settings=Settings(theme=self.ident)
        save_settings(self.root,self.settings)

    def test_exact_archive_and_identity_with_damaged_derived(self):
        (theme_dir(self.root,self.ident)/"day.bmp").write_bytes(b"damaged derived")
        rows=[{"id":self.ident,"name":"Six","sha256":{
            p:hashlib.sha256(v).hexdigest() for p,v in self.images.items()}}]
        expected=content_identity(self.settings,rows)
        self.assertEqual(verified_source_identity(self.root,self.settings),expected)
        with patch("shiftme.full_backup._images",side_effect=AssertionError("must not materialize collection")):
            write_verified_library(self.root,self.settings,self.dest)
            self.assertEqual(inspect_library(self.dest),(self.settings,("Six",)))
            result=inspect_library(self.dest,with_receipt=True,with_identity=True)
            self.assertEqual(result[-1],expected)
        with zipfile.ZipFile(self.dest) as z:
            for phase,data in self.images.items():
                self.assertEqual(z.read(self.ident+"/"+phase+".image"),data)

    def test_metadata_only_inspection_streams_without_reading_whole_image(self):
        write_verified_library(self.root,self.settings,self.dest)
        with patch("shiftme.full_backup._archive_image",side_effect=AssertionError("full read")):
            self.assertEqual(inspect_library(self.dest),(self.settings,("Six",)))

    def test_invalid_late_original_never_publishes_partial_archive(self):
        path=theme_dir(self.root,self.ident)/"night.original"
        path.write_bytes(b"invalid")
        with self.assertRaisesRegex(ValueError,"integrity mismatch"):
            write_verified_library(self.root,self.settings,self.dest)
        self.assertFalse(self.dest.exists())
        self.assertEqual(list(self.dest.parent.glob(".shiftme-library-*")),[])

    def test_manifest_change_during_iteration_rejected_at_end(self):
        name,items=durable_original_items(self.root,self.ident)
        self.assertEqual(name,"Six")
        self.assertEqual(next(items)[0],PHASES[0])
        path=theme_dir(self.root,self.ident)/"manifest.json"
        meta=json.loads(path.read_text())
        meta["name"]="Different"
        path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError,"manifest changed"):
            list(items)


    def test_automatic_generation_inventory_streams_or_decodes_one_at_a_time(self):
        from shiftme.snapshots import create_generation,inventory
        self.assertEqual(create_generation(self.root),(2,0))
        with patch("shiftme.snapshots._archive_image",side_effect=AssertionError("full read")):
            valid,damaged=inventory(self.root)
            self.assertEqual((len(valid),len(damaged)),(2,0))
        with patch("shiftme.snapshots._archive_image",wraps=__import__(
                "shiftme.full_backup",fromlist=["_archive_image"])._archive_image) as read:
            valid,damaged=inventory(self.root,decode=True)
            self.assertEqual((len(valid),len(damaged)),(2,0))
            self.assertEqual(read.call_count,12)
