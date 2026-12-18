import tempfile
import unittest
from pathlib import Path
from tools.installed_inventory import scan,row,verify_installed,manifest_map,safe_rel,STATIC

class InstalledIntegrity(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        (self.root/"_internal").mkdir()
        (self.root/"ShiftMe.exe").write_bytes(b"app")
        (self.root/"_internal"/"valid.dll").write_bytes(b"library")
        self.bundle=scan(self.root)
        for name in STATIC|{"unins000.exe","unins000.dat"}:
            (self.root/name).write_bytes(name.encode())
        self.static=[row(self.root/name,name) for name in sorted(STATIC)]
    def test_exact_installed_tree_and_legacy_mode(self):
        self.assertEqual(verify_installed(self.root,self.bundle,self.static)["expected_verified"],5)
        self.assertTrue(verify_installed(self.root,self.bundle)["legacy_static_unbound"])
        (self.root/"_internal"/"old.dll").write_bytes(b"stale")
        with self.assertRaisesRegex(RuntimeError,"Unexpected installed files"):
            verify_installed(self.root,self.bundle,self.static)
        self.assertTrue((self.root/"_internal"/"old.dll").exists())
    def test_changed_static_and_missing_lifecycle_refused(self):
        (self.root/"LICENSE.en.txt").write_bytes(b"changed")
        with self.assertRaisesRegex(RuntimeError,"Installed content mismatch"):
            verify_installed(self.root,self.bundle,self.static)
        (self.root/"LICENSE.en.txt").write_bytes(b"LICENSE.en.txt")
        (self.root/"unins000.dat").unlink()
        with self.assertRaisesRegex(RuntimeError,"Missing installer lifecycle"):
            verify_installed(self.root,self.bundle,self.static)
    def test_historical_guide_is_only_allowed_with_bound_upgrade_evidence(self):
        guide=self.root/"TaskbarPinning.txt"
        guide.write_bytes(b"historical guide")
        legacy=row(guide,guide.name)
        with self.assertRaisesRegex(RuntimeError,"Unexpected installed files"):
            verify_installed(self.root,self.bundle,self.static)
        self.assertEqual(verify_installed(self.root,self.bundle,self.static+[legacy],historical=True)["expected_verified"],6)
        self.assertEqual(verify_installed(self.root,self.bundle,self.static,legacy_guide=legacy)["expected_verified"],6)
        guide.write_bytes(b"unrelated replacement")
        with self.assertRaisesRegex(RuntimeError,"Installed content mismatch"):
            verify_installed(self.root,self.bundle,self.static,legacy_guide=legacy)
        self.assertEqual(guide.read_bytes(),b"unrelated replacement")
        guide.unlink()
        self.assertEqual(verify_installed(self.root,self.bundle,self.static,legacy_guide=legacy)["expected_verified"],5)

    def test_manifest_rejects_paths_duplicates_and_case_collisions(self):
        for value in ("../x","a/../b","C:/x","a\\b","a//b","NUL.txt","a. ","x:stream"):
            with self.assertRaises(ValueError): safe_rel(value)
        one=self.bundle[0]
        with self.assertRaises(ValueError): manifest_map([one,{**one,"path":one["path"].upper()}])
        with self.assertRaises(ValueError): manifest_map([{**one,"bytes":True}])

    def test_compiler_banner_not_launcher_zero_resource(self):
        from tools.build_windows_setup import engine_version
        self.assertEqual(engine_version("header\nCompiler engine version: Inno Setup 6.7.1\nbody"),"6.7.1")
        for output in ("Inno Setup 6","Compiler engine version: Inno Setup 6.7.1\nCompiler engine version: Inno Setup 6.7.2","Compiler engine version: Inno Setup unknown"):
            with self.assertRaises(ValueError): engine_version(output)
