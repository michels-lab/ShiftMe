"""Real product archive roundtrip from a selected artwork backup."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from PIL import Image, PngImagePlugin
from shiftme.core import PHASES, Settings, load_settings
from shiftme.collection_import import inspect_collection, add_collection
from shiftme.library import originals
from tools import living_worlds as art
from tools.living_worlds_batch import build


class BatchReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.audit = self.root / "audit.json"
        self.dest = self.root / "delivery"
        self.archive = self.root / "backup.zip"
        self.rows = []
        self.data = {}
        with zipfile.ZipFile(self.archive, "w") as z:
            for index, name in enumerate(("Forest", "Garden")):
                phases, missing = {}, []
                for i, phase in enumerate(PHASES):
                    if index and phase == "night":
                        phases[phase] = {"status": "missing_or_insufficient"}
                        missing.append(phase)
                        continue
                    file = name + "/" + phase + ".png"
                    out = BytesIO()
                    Image.new("RGB", (64,36), (index*90+i*12, 45, 80)).save(out, "PNG")
                    data = out.getvalue()
                    self.data[file] = data
                    z.writestr(file, data)
                    phases[phase] = {"status": "visual_candidate", "zip": self.archive.name,
                                     "path": file, "sha256": art.sha(data), "size": [64,36]}
                self.rows.append({"world": name, "phases": phases, "missing": missing})
        self.save()

    def save(self, **changes):
        obj = {"schema":1, "world_count":2, "target":12, "candidate_count":11,
               "missing_count":1, "complete_visual_candidates":1, "worlds":self.rows}
        self.audit.write_text(json.dumps(obj | changes), encoding="utf-8")

    def test_exact_original_roundtrip_and_safe_collection_add(self):
        before = self.archive.read_bytes()
        build(self.audit, self.root, self.dest)
        report = json.loads((self.dest/"manifest.json").read_bytes())
        self.assertEqual(report["status"], "preview_only_not_official")
        self.assertEqual(report["candidate_count"],11)
        self.assertEqual(report["worlds"][1]["missing"],["night"])
        self.assertFalse((self.dest/"garden").exists())
        archive = self.dest/"forest"/"forest.shiftme"
        preview = inspect_collection(archive)
        profile = self.root/"test-profile"
        profile.mkdir()
        expected = Settings()
        result = add_collection(profile, archive, expected, expected_digest=preview.archive_sha256)
        self.assertEqual(load_settings(profile), expected)
        self.assertEqual(originals(profile,result.ident),("Forest",{p:self.data["Forest/"+p+".png"] for p in PHASES}))
        again = add_collection(profile,archive,expected,expected_digest=preview.archive_sha256)
        self.assertFalse(again.added)
        self.assertEqual(again.ident,result.ident)
        self.assertEqual(before,self.archive.read_bytes())
        with self.assertRaises(FileExistsError):
            build(self.audit,self.root,self.dest)

    def test_invalid_incomplete_world_blocks_whole_publication(self):
        self.rows[1]["phases"]["noon"]["sha256"] = "0"*64
        self.save()
        with self.assertRaisesRegex(ValueError,"changed"):
            build(self.audit,self.root,self.dest)
        self.assertFalse(self.dest.exists())

    def test_audit_count_or_unsafe_path_rejected(self):
        self.save(candidate_count=12)
        with self.assertRaisesRegex(ValueError,"count"):
            build(self.audit,self.root,self.dest)
        self.rows[0]["phases"]["day"]["zip"] = "../backup.zip"
        self.save()
        with self.assertRaisesRegex(ValueError,"Unsafe"):
            build(self.audit,self.root,self.dest)
        self.assertFalse(self.dest.exists())

    def test_duplicate_pixels_even_when_png_bytes_differ(self):
        out=BytesIO()
        with Image.open(BytesIO(self.data["Forest/day.png"])) as im:
            info=PngImagePlugin.PngInfo()
            info.add_text("different","metadata")
            im.save(out,"PNG",pnginfo=info)
        b=out.getvalue()
        with zipfile.ZipFile(self.archive,"a") as z:
            z.writestr("alternate.png",b)
        self.rows[0]["phases"]["noon"].update(path="alternate.png",sha256=art.sha(b))
        self.save()
        with self.assertRaisesRegex(ValueError,"Duplicate decoded"):
            build(self.audit,self.root,self.dest)
        self.assertFalse(self.dest.exists())


if __name__ == "__main__":
    unittest.main()
