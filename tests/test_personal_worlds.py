"""Included personal art uses the native consent/import path, not official art."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from shiftme.art import scene
from shiftme.collection_transport import add_selection
from shiftme.core import PHASES, Schedule, Settings, load_settings, save_settings
from shiftme.library import create_theme, originals
from shiftme.personal_worlds import STATUS, inspect_included
from tools import living_worlds as art
from tools.personal_worlds_bundle import build, verify_packaged


class PersonalWorldsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        self.output = Path(self.tmp.name) / "payload"
        self.images = {phase: scene(phase, 36, 20) for phase in PHASES}
        folder = self.repo / "source"
        folder.mkdir()
        for phase, data in self.images.items():
            # The fixture art generator returns BMP; encode a distinct PNG for capture.
            from PIL import Image
            from io import BytesIO
            image = Image.open(BytesIO(data))
            image.save(folder / (phase + ".png"))
        self.images = {phase: (folder / (phase + ".png")).read_bytes() for phase in PHASES}
        path = art.capture(self.repo, "test-world", "personal-test", folder, "Synthetic test data")
        self.selection = self.repo / "artwork-source" / "personal-preview-selection.json"
        self.selection.write_bytes(art.json_bytes({"schema": 1, "status": STATUS,
            "worlds": [{"id": "test-world", "name": "Test World", "revision": "personal-test",
                        "manifest_sha256": art.sha_file(path / "manifest.json")}]}))

    def test_native_import_and_repeat_preserve_active_profile(self):
        self.assertEqual(build(self.repo, self.output), 1)
        selection = inspect_included(self.output)
        self.assertEqual(len(selection.previews), 1)
        self.assertEqual(selection.previews[0].name, "Test World")
        root = Path(self.tmp.name) / "profile"
        active = create_theme(root, "Current", self.images)
        initial = Settings(theme=active)
        save_settings(root, initial)
        current = Settings(Schedule(("00:15","05:30","08:30","12:30","17:30","21:30")),active,True,"fit")
        save_settings(root,current)
        before = {p.name: p.read_bytes() for p in root.glob("settings*.json")}
        first = add_selection(root, selection, current)
        self.assertEqual(len(first), 1)
        self.assertTrue(first[0].added)
        self.assertEqual(originals(root, first[0].ident), ("Test World", self.images))
        self.assertFalse(add_selection(root, selection, current)[0].added)
        self.assertEqual(load_settings(root), current)
        self.assertEqual({p.name: p.read_bytes() for p in root.glob("settings*.json")}, before)

    def test_package_tampering_extra_file_and_wrong_receipt_fail_closed(self):
        build(self.repo, self.output)
        bundle = Path(self.tmp.name) / "dist"
        packaged = bundle / "_internal" / "personal-worlds"
        shutil.copytree(self.output, packaged)
        self.assertEqual(verify_packaged(self.output, bundle), 1)
        manifest = packaged / "manifest.json"
        data = json.loads(manifest.read_text())
        data["packs"][0]["phases"]["dawn"] = "0" * 64
        manifest.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            inspect_included(packaged)
        with self.assertRaises(ValueError):
            verify_packaged(self.output, bundle)
        manifest.write_bytes((self.output/"manifest.json").read_bytes())
        extra = packaged / "extra.txt"
        extra.write_text("unexpected")
        with self.assertRaises(ValueError):
            inspect_included(packaged)
        extra.unlink()
        archive = packaged / "test-world.shiftme"
        with archive.open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaises(ValueError):
            verify_packaged(self.output, bundle)
        with self.assertRaises(ValueError):
            inspect_included(packaged)

    def test_wrong_source_manifest_blocks_build_without_partial_output(self):
        data = json.loads(self.selection.read_text())
        data["worlds"][0]["manifest_sha256"] = "0" * 64
        self.selection.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            build(self.repo, self.output)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
