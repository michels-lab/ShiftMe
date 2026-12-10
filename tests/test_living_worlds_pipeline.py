"""Offline end-to-end authoring tests; remote proof uses a disposable bare Git repo."""
from io import BytesIO
from pathlib import Path
import json
import subprocess
import tempfile
import unittest

from PIL import Image
from shiftme.core import PHASES
from tools import living_worlds as worlds


def make_frames(folder, dimensions=(64, 36), duplicate=False):
    folder.mkdir()
    for index, phase in enumerate(PHASES):
        image = Image.new("RGB", dimensions, (0 if duplicate else index * 30, 90, 170))
        image.save(folder / (phase + ".png"))
        image.close()


class WorldPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "checkout"
        self.repo.mkdir()
        self.src = self.root / "source"

    def capture(self, size=(64, 36), duplicate=False):
        make_frames(self.src, size, duplicate)
        return worlds.capture(self.repo, "forest", "concept-01", self.src, "Synthetic QA fixture")

    def git(self, *args):
        return worlds.git(self.repo, *args)

    def push(self):
        remote = self.root / "remote.git"
        self.git("init", "-b", "main")
        self.git("config", "user.name", "ShiftMe fixture")
        self.git("config", "user.email", "shiftme@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("init", "--bare", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("add", "artwork-source")
        self.git("commit", "-m", "Preserve original fixture")
        self.git("push", "origin", "main")
        return self.git("rev-parse", "HEAD").decode().strip()

    def test_capture_preserves_bytes_and_no_overwrite(self):
        directory = self.capture()
        manifest, snapshot = worlds.verify_directory(directory, "forest", "concept-01")
        self.assertEqual(set(manifest["images"]), set(PHASES))
        for phase in PHASES:
            name = phase + ".png"
            self.assertEqual(snapshot[name], (self.src / name).read_bytes())
        with self.assertRaises(FileExistsError):
            worlds.capture(self.repo, "forest", "concept-01", self.src, "Another revision")
        with self.assertRaisesRegex(ValueError, "1920"):
            worlds.production_entry(manifest, "Forest", "Test")
        self.assertEqual((directory / "manifest.json").read_bytes(), snapshot["manifest.json"])

    def test_missing_and_ambiguous_input_never_publish(self):
        make_frames(self.src)
        (self.src / "dawn.png").unlink()
        with self.assertRaisesRegex(ValueError, "dawn"):
            worlds.capture(self.repo, "forest", "concept-01", self.src, "Test")
        self.assertFalse(worlds.original_dir(self.repo, "forest", "concept-01").exists())
        (self.src / "dawn.png").write_bytes((self.src / "day.png").read_bytes())
        (self.src / "dawn.jpg").write_bytes((self.src / "day.png").read_bytes())
        with self.assertRaisesRegex(ValueError, "dawn"):
            worlds.capture(self.repo, "forest", "concept-01", self.src, "Test")
        self.assertFalse(worlds.original_dir(self.repo, "forest", "concept-01").exists())

    def test_tampering_extra_files_and_duplicate_manifest_keys(self):
        directory = self.capture()
        original = (directory / "night.png").read_bytes()
        (directory / "night.png").write_bytes((directory / "day.png").read_bytes())
        with self.assertRaises(ValueError):
            worlds.verify_directory(directory, "forest", "concept-01")
        (directory / "night.png").write_bytes(original)
        (directory / "unknown.txt").write_text("retain me")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            worlds.verify_directory(directory, "forest", "concept-01")
        self.assertTrue((directory / "unknown.txt").exists())
        (directory / "unknown.txt").unlink()
        file = directory / "manifest.json"
        file.write_bytes(file.read_bytes().replace(b'{', b'{"schema":1,', 1))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            worlds.verify_directory(directory, "forest", "concept-01")

    def test_duplicate_pixels_even_with_different_encoded_bytes(self):
        from PIL.PngImagePlugin import PngInfo
        make_frames(self.src, (1920,1080), duplicate=True)
        for index, phase in enumerate(PHASES):
            path = self.src / (phase + ".png")
            with Image.open(path) as image:
                copy = image.copy()
            metadata = PngInfo()
            metadata.add_text("fixture", str(index))
            copy.save(path, pnginfo=metadata)
            copy.close()
        directory = worlds.capture(self.repo, "forest", "concept-01", self.src, "Test")
        manifest, _ = worlds.verify_directory(directory, "forest", "concept-01")
        self.assertEqual(len({v["sha256"] for v in manifest["images"].values()}), 6)
        with self.assertRaisesRegex(ValueError, "distinct"):
            worlds.production_entry(manifest, "Forest", "Test")

    def test_real_remote_roundtrip_production_and_no_profile_mutation(self):
        directory = self.capture((1920,1080))
        commit = self.push()
        manifest, snapshot = worlds.verify_directory(directory, "forest", "concept-01")
        self.assertEqual(worlds.remote_snapshot(self.repo, "forest", "concept-01", snapshot, "origin", "main"), commit)
        output = self.root / "production"
        worlds.prepare(self.repo, "forest", "concept-01", output, "origin", "main", "Forest", "Test", "Synthetic QA approval")
        entry = json.loads((output / "catalog-entry.json").read_bytes())
        receipt = json.loads((output / "production-receipt.json").read_bytes())
        self.assertEqual(receipt["verified_commit"], commit)
        self.assertEqual(entry["dimensions"], [1920,1080])
        for phase in PHASES:
            file = entry["images"][phase]["file"]
            self.assertEqual((output / "branding" / "wallpaper-packs" / "forest" / file).read_bytes(), snapshot[file])
        # Native portable artifact goes through the exact same parser and
        # import transaction as the Windows application.
        from shiftme.recovery import verify_bundle, import_selected, inspect_selected
        from shiftme.core import Settings, load_settings
        from shiftme.library import originals
        archive = output / "forest.shiftme"
        archive_settings, archive_name, archive_images = verify_bundle(archive)
        self.assertEqual(archive_name, "Forest")
        self.assertFalse(archive_settings.automatic)
        self.assertEqual(archive_images, {p: snapshot[entry["images"][p]["file"]] for p in PHASES})
        self.assertEqual(receipt["portable_archive"]["sha256"], worlds.sha(archive.read_bytes()))
        self.assertFalse(receipt["portable_archive"]["automation"])
        profile = self.root / "separate-user-profile"
        profile.mkdir()
        _, _, digest = inspect_selected(archive)
        restored = import_selected(profile, archive, Settings(), expected_digest=digest)
        self.assertFalse(restored.automatic)
        self.assertEqual(load_settings(profile), restored)
        self.assertEqual(originals(profile, restored.theme), ("Forest", archive_images))
        viewer = (output / "review.html").read_text(encoding="utf-8")
        self.assertIn("branding/wallpaper-packs/forest/midnight.png", viewer)
        self.assertIn("Comparar encuadre", viewer)
        self.assertFalse((self.repo / "branding").exists())
        self.assertFalse((self.repo / "settings.json").exists())
        with self.assertRaisesRegex(ValueError, "cannot modify"):
            worlds.prepare(self.repo, "forest", "concept-01", directory / "nested", "origin", "main", "Forest", "Test", "QA")
        with self.assertRaises(FileExistsError):
            worlds.prepare(self.repo, "forest", "concept-01", output, "origin", "main", "Forest", "Test", "QA")

    def test_draft_review_preserves_six_separate_images_without_approval(self):
        directory = self.capture()
        _, snapshot = worlds.verify_directory(directory, "forest", "concept-01")
        out = self.root / "review"
        worlds.review(self.repo, "forest", "concept-01", out)
        self.assertEqual({p.name:p.read_bytes() for p in (out / "originals").iterdir()}, snapshot)
        html = (out / "review.html").read_text(encoding="utf-8")
        self.assertIn("Borrador de arte", html)
        self.assertIn("Comparar encuadre", html)
        self.assertIn("Reproducir ciclo", html)
        for phase in PHASES:
            self.assertIn("originals/" + phase + ".png", html)
        self.assertNotIn("https://", html)
        self.assertFalse((out / "forest.shiftme").exists())
        with self.assertRaises(FileExistsError):
            worlds.review(self.repo, "forest", "concept-01", out)
        with self.assertRaises(ValueError):
            worlds.review(self.repo, "forest", "concept-01", directory / "nested")
        self.assertEqual(worlds.verify_directory(directory, "forest", "concept-01")[1], snapshot)

    def test_remote_lfs_pointer_is_not_backup(self):
        directory = self.capture()
        self.push()
        _, snapshot = worlds.verify_directory(directory, "forest", "concept-01")
        file = directory / "night.png"
        file.write_bytes(b"version https://git-lfs.github.com/spec/v1\n")
        self.git("add", str(file))
        self.git("commit", "-m", "Negative pointer fixture")
        self.git("push", "origin", "main")
        file.write_bytes(snapshot["night.png"])
        with self.assertRaisesRegex(ValueError, "Remote bytes differ"):
            worlds.remote_snapshot(self.repo, "forest", "concept-01", snapshot, "origin", "main")

    def test_cli_rejects_local_fixture_remote_as_production(self):
        self.capture()
        self.push()
        with self.assertRaisesRegex(ValueError, "canonical"):
            worlds.require_shiftme_remote(self.repo, "origin")
        self.git("remote", "set-url", "origin", "https://github.com/michels-lab/ShiftMe.git")
        worlds.require_shiftme_remote(self.repo, "origin")
        self.git("remote", "set-url", "origin", "https://github.com/michels-lab/michel-s-life.git")
        with self.assertRaises(ValueError):
            worlds.require_shiftme_remote(self.repo, "origin")

    def test_wrong_world_or_unsafe_slug_rejected(self):
        directory = self.capture()
        with self.assertRaises(ValueError):
            worlds.verify_directory(directory, "other", "concept-01")
        with self.assertRaises(ValueError):
            worlds.original_dir(self.repo, "../other", "concept-01")


if __name__ == "__main__":
    unittest.main()
