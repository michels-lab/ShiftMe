import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shiftme.archive_publish import publish_new
from shiftme.core import Settings,save_settings
from shiftme.full_backup import export_library,inspect_library
from shiftme.recovery import export_selected,inspect_selected

class ArchivePublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        self.root=self.folder/"profile"
        self.settings=Settings()
        save_settings(self.root,self.settings)

    def test_exclusive_publish_does_not_overwrite_existing_path(self):
        staged=self.folder/"stage"
        dest=self.folder/"dest"
        staged.write_bytes(b"candidate")
        dest.write_bytes(b"owner data")
        with self.assertRaises(FileExistsError):
            publish_new(staged,dest)
        self.assertEqual(dest.read_bytes(),b"owner data")
        self.assertEqual(staged.read_bytes(),b"candidate")

    def test_late_collision_preserves_destination_and_cleans_stage(self):
        for module,writer,suffix in (
            ("shiftme.full_backup",export_library,".shiftmelibrary"),
            ("shiftme.recovery",export_selected,".shiftme")):
            dest=self.folder/("late"+suffix)
            def race(staged,target):
                Path(target).write_bytes(b"other writer")
                publish_new(staged,target)
            with self.subTest(module=module), patch(module+".publish_new",side_effect=race):
                with self.assertRaises(FileExistsError):
                    writer(self.root,self.settings,dest)
            self.assertEqual(dest.read_bytes(),b"other writer")
            self.assertFalse(list(self.folder.glob(".shiftme-*")))

    @unittest.skipUnless(os.name=="nt","Requires Windows no-replace rename semantics")
    def test_windows_export_does_not_depend_on_hardlinks(self):
        library=self.folder/"library.shiftmelibrary"
        selected=self.folder/"selected.shiftme"
        with patch("shiftme.archive_publish.os.link",side_effect=OSError("filesystem has no hard links")):
            export_library(self.root,self.settings,library)
            export_selected(self.root,self.settings,selected)
        self.assertEqual(inspect_library(library)[0],self.settings)
        self.assertEqual(inspect_selected(selected)[0],self.settings)
        self.assertFalse(list(self.folder.glob(".shiftme-*")))

    def test_stale_selected_settings_never_publish(self):
        dest=self.folder/"stale.shiftme"
        with self.assertRaisesRegex(ValueError,"Settings changed"):
            export_selected(self.root,Settings(automatic=True),dest)
        self.assertFalse(dest.exists())

    def test_dangling_destination_is_not_followed(self):
        target=self.folder/"unintended"
        for writer,suffix in ((export_selected,".shiftme"),(export_library,".shiftmelibrary")):
            link=self.folder/("link"+suffix)
            try:
                link.symlink_to(target)
            except (OSError,NotImplementedError):
                self.skipTest("Filesystem or OS denies symlink creation")
            with self.assertRaises((ValueError,FileExistsError)):
                writer(self.root,self.settings,link)
            self.assertTrue(link.is_symlink())
            self.assertFalse(target.exists())

    def test_selected_and_full_progress_and_roundtrip(self):
        from shiftme.full_backup import import_library
        from shiftme.recovery import import_selected
        from shiftme.core import load_settings
        for export,inspect,restore,suffix in (
            (export_selected,inspect_selected,import_selected,".shiftme"),
            (export_library,lambda p:inspect_library(p,with_receipt=True),import_library,".shiftmelibrary")):
            dest=self.folder/("progress"+suffix)
            events=[]
            export(self.root,self.settings,dest,progress=lambda *args:events.append(args))
            self.assertIn(("Publicando archivo verificado",0,1),events)
            receipt=inspect(dest)[-1]
            target=self.folder/("target"+suffix)
            target.mkdir()
            events=[]
            restore(target,dest,Settings(),expected_digest=receipt,progress=lambda *args:events.append(args))
            self.assertFalse(load_settings(target).automatic)
            self.assertTrue(any("Guardando" in x[0] for x in events))
