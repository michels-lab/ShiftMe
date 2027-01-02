import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tools.published_baseline import metadata,checked_published,NAME,TAG
from shiftme.updates import RELEASES

class PublishedBaselineTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.asset=self.root/NAME
        self.asset.write_bytes(b"historical test bytes")
        self.row={"name":NAME,"state":"uploaded","size":self.asset.stat().st_size,
                  "digest":"sha256:"+hashlib.sha256(self.asset.read_bytes()).hexdigest(),
                  "browser_download_url":RELEASES+"/download/"+TAG+"/"+NAME}
        self.release={"tag_name":TAG,"draft":False,"prerelease":False,
                      "html_url":RELEASES+"/tag/"+TAG,"assets":[self.row]}
        self.write()

    def write(self):
        (self.root/"release.json").write_text(json.dumps(self.release),encoding="utf-8")

    def test_exact_asset(self):
        path,receipt=checked_published(self.root)
        self.assertEqual(path,self.asset)
        self.assertEqual(receipt["asset_sha256"],self.row["digest"][7:])

    def test_wrong_bytes(self):
        self.asset.write_bytes(b"other historical data")
        with self.assertRaises(ValueError):checked_published(self.root)

    def test_missing_digest_and_nonstable_release(self):
        self.row.pop("digest")
        self.write()
        with self.assertRaises(ValueError):metadata(self.root/"release.json")
        self.row["digest"]="sha256:"+hashlib.sha256(self.asset.read_bytes()).hexdigest()
        self.release["prerelease"]=True
        self.write()
        with self.assertRaises(ValueError):metadata(self.root/"release.json")

    def test_wrong_origin(self):
        self.row["browser_download_url"]="https://example.org/"+NAME
        self.write()
        with self.assertRaises(ValueError):checked_published(self.root)
