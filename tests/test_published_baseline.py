import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from tools.published_baseline import metadata,checked_published,observed_inventory,NAME,TAG,SOURCE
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
        for key,value in (("ASSET_SHA256",self.row["digest"][7:]),("ASSET_SIZE",self.row["size"])):
            mock=patch("tools.published_baseline."+key,value)
            mock.start()
            self.addCleanup(mock.stop)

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

    def test_repository_metadata_cannot_replace_pinned_asset(self):
        self.asset.write_bytes(b"replacement")
        self.row["digest"]="sha256:"+hashlib.sha256(self.asset.read_bytes()).hexdigest()
        self.row["size"]=self.asset.stat().st_size
        self.write()
        with self.assertRaisesRegex(ValueError,"pinned public asset"):
            checked_published(self.root)

class InstalledInventoryTests(unittest.TestCase):
    def row(self,path,data=b"original"):
        return {"path":path,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}

    def setUp(self):
        self.bundle=[self.row("ShiftMe.exe"),self.row("_internal/runtime.dll")]
        self.static=[self.row(n) for n in ("LICENSE.en.txt","LICENSE.es.txt","LICENSE.txt")]
        self.generated=[self.row(n) for n in ("unins000.exe","unins000.dat")]
        self.rebuild={"schema":"shiftme-setup-build-v1","source_commit":SOURCE,"version":"0.2.5",
                      "bundle":self.bundle,"installed_static":self.static}

    def test_rebuilt_exe_and_dll_need_not_be_identical(self):
        actual=[self.row("ShiftMe.exe",b"published exe"),self.row("_internal/runtime.dll",b"published dll")]
        bundle,static,changed=observed_inventory(actual+self.static+self.generated,self.rebuild)
        self.assertEqual(changed,["_internal/runtime.dll","shiftme.exe"])
        self.assertEqual({r["sha256"] for r in bundle},{r["sha256"] for r in actual})

    def test_missing_extra_or_legal_change_rejected(self):
        for rows in (self.bundle[1:]+self.static+self.generated,
                     self.bundle+self.static+self.generated+[self.row("_internal/unknown.dll")],
                     self.bundle+self.static[1:]+[self.row("LICENSE.en.txt",b"changed")]+self.generated,
                     self.bundle+self.static+self.generated[:1]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):
                observed_inventory(rows,self.rebuild)
