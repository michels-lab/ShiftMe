import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tools.native_legacy_manifest import BASELINE,obsolete,write_list

def row(name,data=b"test"):
    return {"path":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}

class LegacyManifestTests(unittest.TestCase):
    def setUp(self):
        self.old={"schema":"shiftme-setup-build-v1","source_commit":BASELINE,"version":"0.2.5",
                  "bundle":[row("ShiftMe.exe"),row("_internal/tcl.dll"),
                            row("_internal/shared.dll"),row("third-party-notices/old.txt")]}
        self.new=[row("ShiftMe.exe",b"native"),row("_internal/shared.dll",b"new"),
                  row("engine/ShiftMeEngine.exe")]

    def test_only_exact_obsolete_paths(self):
        self.assertEqual([r["path"] for r in obsolete(self.old,self.new)],
                         ["_internal/tcl.dll","third-party-notices/old.txt"])

    def test_source_and_namespaces_fail_closed(self):
        for change in ({"source_commit":"0"*40},{"version":"0.2.4"},{"schema":"other"}):
            with self.assertRaises(ValueError):obsolete({**self.old,**change},self.new)
        for path in ("personal/photo.jpg","_internal/../settings.json","_internal/A:stream",
                     "_internal/unsafe|name","_internal/CON","_internal/é.txt"):
            with self.subTest(path=path),self.assertRaises(ValueError):
                obsolete({**self.old,"bundle":self.old["bundle"]+[row(path)]},self.new)

    def test_case_collisions_are_rejected(self):
        with self.assertRaises(ValueError):
            obsolete({**self.old,"bundle":self.old["bundle"]+[row("_INTERNAL/TCL.DLL")]},self.new)

    def test_receipt_bound_to_setup_bytes_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            setup=root/"ShiftMe-Setup.exe";setup.write_bytes(b"baseline")
            receipt=root/"setup-build.json"
            receipt.write_text(json.dumps({**self.old,"setup_sha256":hashlib.sha256(b"baseline").hexdigest()}),encoding="utf-8")
            dest=root/"legacy-v025.txt"
            result=write_list(receipt,self.new,dest)
            self.assertEqual(result["count"],2)
            self.assertEqual(result["list_sha256"],hashlib.sha256(dest.read_bytes()).hexdigest())
            self.assertIn(b"_internal\\tcl.dll|",dest.read_bytes())
            with self.assertRaises(FileExistsError):write_list(receipt,self.new,dest)
            setup.write_bytes(b"different")
            with self.assertRaises(ValueError):write_list(receipt,self.new,root/"new.txt")

    def test_distinct_published_hashes_are_bounded_to_exact_paths(self):
        from tools.native_legacy_manifest import retirement_variants
        from tools.published_baseline import SCHEMA
        official={**self.old,"schema":SCHEMA,"bundle":[
            row("ShiftMe.exe",b"published"),row("_internal/tcl.dll",b"published runtime"),
            row("_internal/shared.dll"),row("third-party-notices/old.txt")]}
        result=dict(retirement_variants(self.old,official,self.new))
        self.assertEqual(result["_internal/tcl.dll"],sorted([
            row("x")["sha256"],row("x",b"published runtime")["sha256"]]))
        self.assertEqual(result["third-party-notices/old.txt"],[row("x")["sha256"]])
        with self.assertRaisesRegex(ValueError,"path sets"):
            retirement_variants(self.old,{**official,"bundle":official["bundle"][:-1]},self.new)
