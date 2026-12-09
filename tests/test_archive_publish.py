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
