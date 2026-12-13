"""Regression: no last-writer-wins or invented art across partial selections."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from PIL import Image
from shiftme.core import PHASES
from tools import living_worlds as art
from tools.living_worlds_audit_merge import merge
from tools.living_worlds_batch import build


class AuditMergeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dest = self.root / "merged"

    def audit(self, name, world, phases):
        archive = self.root / (name + ".zip")
        slots = {p: {"status": "missing_or_insufficient"} for p in PHASES}
        with zipfile.ZipFile(archive, "x") as z:
            for phase, color in phases.items():
                out = BytesIO()
                Image.new("RGB", (64, 36), (color, 45, 80)).save(out, "PNG")
                data = out.getvalue()
                member = phase + ".png"
                z.writestr(member, data)
                slots[phase] = {"status": "visual_candidate", "zip": archive.name,
                    "path": member, "sha256": art.sha(data), "size": [64, 36]}
        missing = [p for p in PHASES if p not in phases]
        path = self.root / (name + ".json")
        path.write_bytes(art.json_bytes({"schema": 1, "world_count": 1, "target": 6,
            "candidate_count": len(phases), "missing_count": len(missing),
            "complete_visual_candidates": int(not missing),
            "worlds": [{"world": world, "phases": slots, "missing": missing}]}))
        return path

    def test_complete_from_partial_and_native_delivery(self):
        a = self.audit("a", "Garden", dict(zip(PHASES[:3], (10, 20, 30))))
        b = self.audit("b", "Garden", dict(zip(PHASES[3:], (40, 50, 60))))
        before = [p.read_bytes() for p in (a, b)]
        merge([a, b], self.root, self.dest)
        report = json.loads((self.dest / "receipt.json").read_bytes())
        self.assertEqual(report["candidate_count"], 6)
        self.assertEqual(report["complete_visual_candidates"], 1)
        self.assertEqual(report["audit_sha256"], art.sha_file(self.dest / "audit.json"))
        build(self.dest / "audit.json", self.root, self.root / "delivery")
        self.assertTrue((self.root / "delivery/garden/garden.shiftme").is_file())
        self.assertEqual(before, [p.read_bytes() for p in (a, b)])
        with self.assertRaises(FileExistsError):
            merge([a, b], self.root, self.dest)

    def test_conflicting_phase_rejected(self):
        a = self.audit("a", "Garden", {"midnight": 10})
        b = self.audit("b", "Garden", {"midnight": 20})
        with self.assertRaisesRegex(ValueError, "Conflicting selected phase"):
            merge([a, b], self.root, self.dest)
        self.assertFalse(self.dest.exists())

    def test_cross_batch_pixel_duplicate_rejected(self):
        a = self.audit("a", "Garden", {"midnight": 10})
        b = self.audit("b", "Forest", {"dawn": 10})
        with self.assertRaisesRegex(ValueError, "Duplicate decoded image"):
            merge([a, b], self.root, self.dest)
        self.assertFalse(self.dest.exists())

    def test_exact_repeated_phase_is_idempotent_and_missing_stays_missing(self):
        a = self.audit("a", "Garden", {"midnight": 10})
        b = self.audit("b", "Garden", {"midnight": 10, "day": 20})
        merge([a, b], self.root, self.dest)
        obj = json.loads((self.dest / "audit.json").read_bytes())
        self.assertEqual(obj["candidate_count"], 2)
        self.assertEqual(obj["missing_count"], 4)
        self.assertEqual(obj["worlds"][0]["phases"]["midnight"]["zip"], "a.zip")

    def test_changed_original_rejected_before_publication(self):
        a = self.audit("a", "Garden", {"midnight": 10})
        b = self.audit("b", "Garden", {"day": 20})
        with zipfile.ZipFile(self.root / "b.zip", "w") as z:
            z.writestr("day.png", b"changed")
        with self.assertRaises(ValueError):
            merge([a, b], self.root, self.dest)
        self.assertFalse(self.dest.exists())
