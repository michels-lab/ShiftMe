"""No unapproved, incomplete, or substituted images in official Windows assets."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
from shiftme.core import PHASES
from tools.living_worlds import capture, verify_directory, production_entry, sha, json_bytes
from tools.living_worlds_catalog_gate import verify_catalog, verify_packaged_catalog, REVIEW_CRITERIA


class CatalogGateTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo=Path(temp.name)
        self.root=self.repo/"branding"/"wallpaper-packs"

    def fixture(self, size=(1920,1080)):
        source=self.repo/"fixture"
        source.mkdir()
        for i,phase in enumerate(PHASES):
            Image.new("RGB",size,(i*30,70,90)).save(source/(phase+".png"))
        original=capture(self.repo,"forest","rev-01",source,"Synthetic QA only")
        manifest,snapshot=verify_directory(original,"forest","rev-01")
        entry=production_entry(manifest,"Forest","Synthetic fixture")
        pack=self.root/"forest"
        pack.mkdir(parents=True)
        for f,data in snapshot.items():
            if f!="manifest.json":
                (pack/f).write_bytes(data)
        (self.root/"catalog.json").write_bytes(json_bytes({"schema":1,"packs":[entry]}))
        approvals=self.repo/"artwork-approvals"
        approvals.mkdir()
        approval={"schema":1,"world":"forest","revision":"rev-01","decision":"approved",
                  "owner_approval_reference":"Synthetic QA, not real owner approval",
                  "source_commit":"1"*40,"original_manifest_sha256":sha(snapshot["manifest.json"]),
                  "catalog_entry_sha256":sha(json_bytes(entry)),
                  "review":{criterion:True for criterion in REVIEW_CRITERIA}}
        path=approvals/"forest.json"
        path.write_bytes(json_bytes(approval))
        return original,pack,path,approval

    def test_empty_catalog_is_legal_but_unlisted_draft_is_not(self):
        self.assertEqual(verify_catalog(self.repo),())
        self.root.mkdir(parents=True)
        (self.root/"catalog.json").write_bytes(json_bytes({"schema":1,"packs":[]}))
        self.assertEqual(verify_catalog(self.repo),())
        (self.root/"rejected.png").write_bytes(b"draft")
        with self.assertRaisesRegex(ValueError,"Unlisted"):
            verify_catalog(self.repo)

    def test_exact_six_images_and_review_record_pass(self):
        self.fixture()
        self.assertEqual(verify_catalog(self.repo),("forest",))

    def test_rejection_missing_record_and_failed_review_block(self):
        _,_,path,approval=self.fixture()
        path.unlink()
        with self.assertRaises(ValueError):
            verify_catalog(self.repo)
        approval["decision"]="rejected"
        path.write_bytes(json_bytes(approval))
        with self.assertRaisesRegex(ValueError,"approved"):
            verify_catalog(self.repo)
        approval["decision"]="approved"
        approval["review"]["photorealistic_cinematic"]=False
        path.write_bytes(json_bytes(approval))
        with self.assertRaisesRegex(ValueError,"review"):
            verify_catalog(self.repo)

    def test_actual_packaged_payload_matches_verified_source(self):
        self.fixture()
        bundle=self.repo/"dist"/"ShiftMe"
        actual=bundle/"_internal"/"branding"/"wallpaper-packs"
        with self.assertRaisesRegex(ValueError,"Missing packaged"):
            verify_packaged_catalog(self.repo,bundle)
        shutil.copytree(self.root,actual)
        self.assertEqual(verify_packaged_catalog(self.repo,bundle),("forest",))
        (actual/"forest"/"night.png").write_bytes(b"stale build")
        with self.assertRaisesRegex(ValueError,"differs"):
            verify_packaged_catalog(self.repo,bundle)

    def test_modified_asset_source_or_unlisted_extra_block(self):
        original,pack,path,approval=self.fixture()
        file=pack/"dawn.png"
        before=file.read_bytes()
        file.write_bytes((pack/"day.png").read_bytes())
        with self.assertRaisesRegex(ValueError,"differs"):
            verify_catalog(self.repo)
        file.write_bytes(before)
        extra=pack/"contact-sheet.png"
        extra.write_bytes(b"draft")
        with self.assertRaisesRegex(ValueError,"inventory"):
            verify_catalog(self.repo)
        extra.unlink()
        (original/"night.png").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            verify_catalog(self.repo)


if __name__=="__main__":
    unittest.main()
