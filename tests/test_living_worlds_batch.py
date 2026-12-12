"""Real product archive roundtrip from a selected artwork backup."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image, PngImagePlugin
from shiftme.core import PHASES, Settings, load_settings
from shiftme.collection_import import inspect_collection, add_collection, inspect_collections, add_collections
from shiftme.library import originals
from tools import living_worlds as art
from tools.living_worlds_batch import build
from tools.living_worlds_batch_verify import verify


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
        lot = report["distribution_lots"][0]
        self.assertEqual(lot["worlds"],["forest"])
        self.assertEqual(art.sha_file(self.dest/lot["file"]),lot["sha256"])
        with zipfile.ZipFile(self.dest/lot["file"]) as z:
            self.assertEqual(z.namelist(),["forest.shiftme"])
            self.assertEqual(z.read("forest.shiftme"),archive.read_bytes())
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

    def test_distribution_lots_roundtrip_through_native_multi_import(self):
        out=BytesIO()
        Image.new("RGB",(64,36),(155,120,91)).save(out,"PNG")
        data=out.getvalue()
        member="Garden/night.png"
        with zipfile.ZipFile(self.archive,"a") as z:
            z.writestr(member,data)
        self.data[member]=data
        self.rows[1]["phases"]["night"]={"status":"visual_candidate",
            "zip":self.archive.name,"path":member,"sha256":art.sha(data),"size":[64,36]}
        self.rows[1]["missing"]=[]
        self.save(candidate_count=12,missing_count=0,complete_visual_candidates=2)
        build(self.audit,self.root,self.dest,lot_bytes=1)
        report=json.loads((self.dest/"manifest.json").read_bytes())
        self.assertEqual(report["audit_sha256"],art.sha(self.audit.read_bytes()))
        lots=report["distribution_lots"]
        self.assertEqual([x["worlds"] for x in lots],[["forest"],["garden"]])
        paths=[]
        for item in lots:
            path=self.dest/item["file"]
            self.assertEqual(art.sha_file(path),item["sha256"])
            self.assertEqual(path.stat().st_size,item["bytes"])
            with zipfile.ZipFile(path) as z:
                self.assertEqual(len(z.namelist()),1)
                world=item["worlds"][0]
                selected=self.root/(world+".shiftme")
                selected.write_bytes(z.read(world+".shiftme"))
                self.assertEqual(selected.read_bytes(),
                                 (self.dest/world/(world+".shiftme")).read_bytes())
                paths.append(selected)
        profile=self.root/"multi-profile"
        profile.mkdir()
        previews=inspect_collections(paths)
        requests=tuple((path,preview.archive_sha256) for path,preview in zip(paths,previews))
        result=add_collections(profile,requests,Settings())
        self.assertEqual([r.name for r in result],["Forest","Garden"])
        self.assertTrue(all(r.added for r in result))
        for row in result:
            self.assertEqual(originals(profile,row.ident),
                (row.name,{p:self.data[row.name+"/"+p+".png"] for p in PHASES}))
        self.assertEqual(load_settings(profile),Settings())
        self.assertFalse((profile/"settings.json").exists())
        self.assertFalse(any(r.added for r in add_collections(profile,requests,Settings())))

    def test_offline_index_and_independent_manifest_receipt(self):
        build(self.audit,self.root,self.dest)
        receipt=art.sha_file(self.dest/"manifest.json")
        report=verify(self.dest,expected_manifest_sha=receipt)
        self.assertEqual(report,{"manifest_sha256":receipt,"complete_worlds":1,
                                "lots":1,"selected_phases":11,"manifest_pinned":True})
        self.assertFalse(verify(self.dest)["manifest_pinned"])
        html=(self.dest/"index.html").read_text(encoding="utf-8")
        self.assertIn('href="forest/review.html"',html)
        self.assertIn('href="forest/forest.shiftme"',html)
        self.assertIn("Garden",html)
        self.assertIn("Incompleto",html)
        self.assertNotIn('href="garden/',html)
        self.assertNotIn("https://",html)
        with self.assertRaisesRegex(ValueError,"Manifest digest"):
            verify(self.dest,expected_manifest_sha="0"*64)

    def test_independent_verifier_detects_corrupt_original_and_extra_file(self):
        build(self.audit,self.root,self.dest)
        original=self.dest/"forest"/"originals"/"day.png"
        before=original.read_bytes()
        original.write_bytes(self.data["Forest/noon.png"])
        with self.assertRaisesRegex(ValueError,"Original mismatch"):
            verify(self.dest)
        original.write_bytes(before)
        extra=self.dest/"unexpected.txt"
        extra.write_text("unrelated")
        with self.assertRaisesRegex(ValueError,"Unexpected delivery inventory"):
            verify(self.dest)
        extra.unlink()
        self.assertEqual(verify(self.dest)["complete_worlds"],1)

    def test_independent_verifier_detects_changed_native_package_and_viewer(self):
        build(self.audit,self.root,self.dest)
        package=self.dest/"forest"/"forest.shiftme"
        before=package.read_bytes()
        package.write_bytes(before+b"changed")
        with self.assertRaisesRegex(ValueError,"Delivery digest mismatch"):
            verify(self.dest)
        package.write_bytes(before)
        viewer=self.dest/"forest"/"review.html"
        viewer.write_text("<html>modified</html>",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Viewer mismatch"):
            verify(self.dest)

    def test_forged_lot_digest_does_not_hide_substituted_native_bytes(self):
        build(self.audit,self.root,self.dest)
        path=self.dest/"manifest.json"
        report=json.loads(path.read_bytes())
        lot=report["distribution_lots"][0]
        archive=self.dest/lot["file"]
        with zipfile.ZipFile(archive) as z:
            data=z.read("forest.shiftme")
        with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_STORED) as z:
            z.writestr("forest.shiftme",bytes([data[0]^1])+data[1:])
        lot["sha256"]=art.sha_file(archive)
        lot["bytes"]=archive.stat().st_size
        path.write_bytes(art.json_bytes(report))
        with self.assertRaisesRegex(ValueError,"Lot member mismatch"):
            verify(self.dest)

    def test_missing_lot_coverage_fails_even_with_consistent_manifest(self):
        build(self.audit,self.root,self.dest)
        path=self.dest/"manifest.json"
        report=json.loads(path.read_bytes())
        report["distribution_lots"]=[]
        path.write_bytes(art.json_bytes(report))
        with self.assertRaisesRegex(ValueError,"Missing package in distribution lots"):
            verify(self.dest)

    def test_readback_failure_prevents_publication(self):
        with patch("tools.living_worlds_batch.verify",side_effect=ValueError("readback failure")):
            with self.assertRaisesRegex(ValueError,"readback failure"):
                build(self.audit,self.root,self.dest)
        self.assertFalse(self.dest.exists())
        self.assertFalse((self.root/".delivery.authoring.lock").exists())
        self.assertEqual(list(self.root.glob(".world-*")),[])

    def test_all_incomplete_worlds_have_no_packages_or_downloads(self):
        self.rows[0]["phases"]["night"]={"status":"missing_or_insufficient"}
        self.rows[0]["missing"]=["night"]
        self.save(candidate_count=10,missing_count=2,complete_visual_candidates=0)
        build(self.audit,self.root,self.dest)
        self.assertEqual(verify(self.dest)["complete_worlds"],0)
        self.assertEqual(verify(self.dest)["lots"],0)
        html=(self.dest/"index.html").read_text(encoding="utf-8")
        self.assertNotIn(".shiftme",html)
        self.assertFalse((self.dest/"lots").exists())

    def test_invalid_lot_size_never_publishes(self):
        with self.assertRaisesRegex(ValueError,"lot payload"):
            build(self.audit,self.root,self.dest,lot_bytes=0)
        self.assertFalse(self.dest.exists())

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
