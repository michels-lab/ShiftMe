"""Exact selected originals to ZIP, native packs and Windows-safe preview."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image
from shiftme.core import PHASES, Settings, load_settings
from shiftme.collection_import import inspect_collection, add_collection
from shiftme.library import originals
from tools import living_worlds as art
from tools.living_worlds_source_intake import intake, verify_intake
from tools.living_worlds_batch import selection
from tools.living_worlds_batch_verify import verify


class IntakeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.output = self.root / "output"
        self.data = {}
        for idx, name in enumerate(("Eden X", "Obsidian Paradise")):
            folder = self.source / name
            folder.mkdir(parents=True)
            for i, phase in enumerate(PHASES):
                if idx and phase == "night":
                    continue
                buf = BytesIO()
                Image.new("RGB", (64,36), (idx*90+i*10, 20, 70)).save(buf,"PNG")
                data = buf.getvalue()
                self.data[name,phase] = data
                (folder/(phase+".png")).write_bytes(data)

    def run_intake(self, **kwargs):
        return intake(self.source,self.output,provenance="Synthetic explicit selection",**kwargs)

    def test_complete_and_partial_world_roundtrip(self):
        self.run_intake(lot_bytes=1)
        receipt = json.loads((self.output/"receipt.json").read_bytes())
        self.assertEqual(receipt["candidate_count"],11)
        self.assertEqual(receipt["missing_count"],1)
        self.assertFalse(receipt["remote_backup_verified"])
        self.assertTrue(verify_intake(self.output,expected_receipt_sha=art.sha_file(self.output/"receipt.json"))["receipt_pinned"])
        self.assertEqual(art.sha_file(self.output/receipt["backup_file"]),receipt["backup_sha256"])
        rows,counts,digest = selection(self.output/"audit.json", self.output)
        self.assertEqual(digest,receipt["audit_sha256"])
        self.assertEqual(counts["complete_visual_candidates"],1)
        self.assertEqual(rows[1][4],["night"])
        with zipfile.ZipFile(self.output/receipt["backup_file"]) as z:
            self.assertEqual(len(z.infolist()),11)
            for (name,phase),data in self.data.items():
                self.assertEqual(z.read(name.lower().replace(" ","-")+"/"+phase+".png"),data)
                self.assertEqual((self.source/name/(phase+".png")).read_bytes(),data)
        delivery=self.output/"delivery"
        self.assertEqual(verify(delivery,expected_manifest_sha=receipt["delivery_manifest_sha256"])["complete_worlds"],1)
        self.assertFalse((delivery/"obsidian-paradise").exists())
        package=delivery/"eden-x"/"eden-x.shiftme"
        preview=inspect_collection(package)
        profile=self.root/"synthetic-profile"
        profile.mkdir()
        result=add_collection(profile,package,Settings(),expected_digest=preview.archive_sha256)
        self.assertEqual(originals(profile,result.ident),("Eden X",{p:self.data["Eden X",p] for p in PHASES}))
        self.assertEqual(load_settings(profile),Settings())
        with self.assertRaises(FileExistsError):
            self.run_intake()

    def test_independent_verification_detects_changed_partial_backup(self):
        self.run_intake()
        receipt=json.loads((self.output/"receipt.json").read_bytes())
        path=self.output/receipt["backup_file"]
        path.write_bytes(path.read_bytes()+b"changed")
        with self.assertRaisesRegex(ValueError,"Original backup digest"):
            verify_intake(self.output)

    def test_receipt_pin_and_extra_files(self):
        self.run_intake()
        with self.assertRaisesRegex(ValueError,"receipt digest"):
            verify_intake(self.output,expected_receipt_sha="0"*64)
        (self.output/"unexpected.txt").write_text("extra",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Unexpected intake inventory"):
            verify_intake(self.output)

    def test_same_originals_produce_identical_backup_across_intakes(self):
        self.run_intake()
        second=self.root/"second"
        intake(self.source,second,provenance="Second independent capture")
        first=json.loads((self.output/"receipt.json").read_bytes())
        other=json.loads((second/"receipt.json").read_bytes())
        self.assertEqual(first["backup_file"],other["backup_file"])
        self.assertEqual((self.output/first["backup_file"]).read_bytes(),
                         (second/other["backup_file"]).read_bytes())

    def test_missing_delivery_pin_fails_closed(self):
        self.run_intake()
        path=self.output/"receipt.json"
        receipt=json.loads(path.read_bytes())
        receipt["delivery_manifest_sha256"]=None
        path.write_bytes(art.json_bytes(receipt))
        with self.assertRaisesRegex(ValueError,"Invalid delivery manifest digest"):
            verify_intake(self.output)

    def test_duplicate_phase_is_never_chosen_automatically(self):
        (self.source/"Eden X"/"dawn.jpg").write_bytes(self.data["Eden X","dawn"])
        with self.assertRaisesRegex(ValueError,"Ambiguous phase"):
            self.run_intake()
        self.assertFalse(self.output.exists())

    def test_duplicate_pixels_block_entire_batch(self):
        (self.source/"Obsidian Paradise"/"day.png").write_bytes(self.data["Eden X","day"])
        with self.assertRaisesRegex(ValueError,"Duplicate decoded"):
            self.run_intake()
        self.assertFalse(self.output.exists())

    def test_unassigned_files_block_instead_of_silent_omission(self):
        (self.source/"Eden X"/"unknown.png").write_bytes(self.data["Eden X","day"])
        with self.assertRaisesRegex(ValueError,"Unexpected source"):
            self.run_intake()
        self.assertFalse(self.output.exists())

    def test_format_mismatch_is_rejected(self):
        old=self.source/"Eden X"/"day.png"
        old.rename(old.with_suffix(".jpg"))
        with self.assertRaisesRegex(ValueError,"extension disagrees"):
            self.run_intake()
        self.assertFalse(self.output.exists())

    def test_output_inside_source_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"inside the source"):
            intake(self.source,self.source/"output",provenance="test")
        self.assertFalse((self.source/"output").exists())

    def test_delivery_failure_cannot_publish_partial_output(self):
        with patch("tools.living_worlds_source_intake.build",side_effect=ValueError("delivery failed")):
            with self.assertRaisesRegex(ValueError,"delivery failed"):
                self.run_intake()
        self.assertFalse(self.output.exists())
        self.assertFalse((self.root/".output.authoring.lock").exists())
        self.assertEqual(list(self.root.glob(".world-*")),[])

    def test_empty_worlds_keep_six_missing_slots(self):
        for path in self.source.rglob("*.png"):
            path.unlink()
        self.run_intake()
        receipt=json.loads((self.output/"receipt.json").read_bytes())
        self.assertEqual(receipt["missing_count"],12)
        self.assertEqual(receipt["complete_visual_candidates"],0)
        self.assertEqual(verify(self.output/"delivery")["lots"],0)


if __name__ == "__main__":
    unittest.main()
