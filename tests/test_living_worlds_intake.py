import json
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
import zipfile

from PIL import Image

from shiftme.core import PHASES
from tools import living_worlds as art
from tools.living_worlds_intake import bridge, blob_sha, SCHEMA
from tools.living_worlds_batch_verify import verify


def png(index):
    buffer = BytesIO()
    Image.new("RGB", (32, 18), (index, 20, 100)).save(buffer, format="PNG")
    return buffer.getvalue()


def metadata(path, data):
    return {"path": path, "bytes": len(data), "sha256": art.sha(data),
            "git_blob_sha": blob_sha(data)}


class IntakeBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "intake"
        self.root.mkdir()
        self.plan_path = self.root.parent / "plan.json"
        self.destination = self.root.parent / "result"
        self.plan = {"schema": 1, "batches": {}, "worlds": [{
            "world": "Eden X", "phases": dict.fromkeys(PHASES)}]}

    def batch(self, name, phases, *, rejected=False, split=False):
        root = self.root / name
        root.mkdir()
        records = []
        for index, phase in enumerate(phases):
            data = png(PHASES.index(phase) + 1)
            path = f"eden-x/candidates/{phase}.png"
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            records.append({**metadata(path, data), "dimensions": [32, 18],
                            "status": "candidate_unreviewed",
                            "storage": {"kind": "standalone_png", "path": path}})
            self.plan["worlds"][0]["phases"][phase] = {"batch": name, "path": path}
        if rejected:
            data = png(200)
            path = "rejected/collage.png"
            (root / "rejected").mkdir()
            record = {**metadata(path, data), "dimensions": [32, 18], "status": "rejected_collage"}
            if split:
                parts = []
                midpoint = len(data) // 2
                for i, part in enumerate((data[:midpoint], data[midpoint:])):
                    filename = path + f".part0{i + 1}"
                    (root / filename).write_bytes(part)
                    parts.append(metadata(filename, part))
                record["storage"] = {"kind": "ordered_raw_parts", "parts": parts}
            else:
                (root / path).write_bytes(data)
                record["storage"] = {"kind": "standalone_png", "path": path}
            records.append(record)
        manifest = {"schema": SCHEMA, "original_byte_commit": "a" * 40, "files": records}
        raw = art.json_bytes(manifest)
        (root / "manifest.json").write_bytes(raw)
        self.plan["batches"][name] = art.sha(raw)
        return root, manifest

    def run_bridge(self):
        self.plan_path.write_bytes(art.json_bytes(self.plan))
        return bridge(self.root, self.plan_path, self.destination)

    def test_complete_two_intakes_native_delivery_and_split_rejection_preserved(self):
        self.batch("batch-1", PHASES[:3], rejected=True, split=True)
        self.batch("batch-2", PHASES[3:])
        result = self.run_bridge()
        receipt = json.loads((result / "receipt.json").read_bytes())
        self.assertEqual(receipt["restored_originals"], 7)
        self.assertEqual(receipt["complete_visual_candidates"], 1)
        with zipfile.ZipFile(result / "backups" / "batch-1.zip") as archive:
            self.assertEqual(archive.read("rejected/collage.png"), png(200))
            self.assertEqual(len(archive.namelist()), 4)
        verify(result / "delivery", expected_manifest_sha=receipt["delivery_manifest_sha256"])
        self.assertTrue((result / "delivery" / "eden-x" / "eden-x.shiftme").is_file())
        with self.assertRaises(FileExistsError):
            self.run_bridge()

    def test_partial_stays_partial(self):
        self.batch("batch-1", PHASES[:1], rejected=True)
        result = self.run_bridge()
        receipt = json.loads((result / "receipt.json").read_bytes())
        self.assertEqual(receipt["candidate_count"], 1)
        self.assertEqual(receipt["missing_count"], 5)
        self.assertEqual(receipt["complete_visual_candidates"], 0)
        self.assertFalse(list((result / "delivery").rglob("*.shiftme")))

    def test_rejected_cannot_be_selected(self):
        self.batch("batch-1", PHASES[:1], rejected=True, split=True)
        self.plan["worlds"][0]["phases"][PHASES[1]] = {
            "batch": "batch-1", "path": "rejected/collage.png"}
        with self.assertRaisesRegex(ValueError, "Rejected"):
            self.run_bridge()
        self.assertFalse(self.destination.exists())

    def test_tampered_unselected_original_blocks_all_output(self):
        root, _ = self.batch("batch-1", PHASES[:1], rejected=True, split=True)
        (root / "rejected/collage.png.part02").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.run_bridge()
        self.assertFalse(self.destination.exists())

    def test_manifest_digest_and_path_traversal_block(self):
        root, manifest = self.batch("batch-1", PHASES[:1])
        manifest["files"][0]["path"] = "../outside.png"
        raw = art.json_bytes(manifest)
        (root / "manifest.json").write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "receipt mismatch"):
            self.run_bridge()
        self.plan["batches"]["batch-1"] = art.sha(raw)
        with self.assertRaisesRegex(ValueError, "Unsafe intake path"):
            self.run_bridge()
        self.assertFalse(self.destination.exists())

    def test_duplicate_pixels_across_slots_block(self):
        self.batch("batch-1", PHASES[:1])
        self.plan["worlds"][0]["phases"][PHASES[1]] = self.plan["worlds"][0]["phases"][PHASES[0]]
        with self.assertRaisesRegex(ValueError, "Duplicate decoded image"):
            self.run_bridge()
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
