from pathlib import Path
import tempfile
import unittest
from tools.native_dependency_inventory import inventory,classify_import

class NativeInventory(unittest.TestCase):
    def test_byte_match_is_not_name_match_or_legal_clearance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); bundle=root/"bundle"; bundle.mkdir()
            dist=root/"dist"; dist.mkdir()
            (bundle/"ShiftMe.exe").write_bytes(b"built")
            (bundle/"match.dll").write_bytes(b"match")
            (dist/"match.dll").write_bytes(b"match")
            (bundle/"changed.pyd").write_bytes(b"changed")
            (dist/"changed.pyd").write_bytes(b"original")
            (bundle/"unknown.dll").write_bytes(b"unknown")
            data=inventory(bundle,[("Pillow fixture","match.dll",dist/"match.dll"),
                        ("CPython fixture","changed.pyd",dist/"changed.pyd")],
                parse=lambda p:[("match.dll","direct"),("unknown-system.dll","delay")] if p.name=="ShiftMe.exe" else [])
            by={x["path"]:x for x in data["binaries"]}
            self.assertEqual(data["summary"]["native_files"],4)
            self.assertEqual(data["summary"]["exact_source_bytes"],1)
            self.assertEqual(data["summary"]["unresolved_imports"],1)
            self.assertEqual(by["changed.pyd"]["source_status"],"SAME_NAME_UNVERIFIED")
            self.assertEqual(by["unknown.dll"]["source_status"],"NO_MATCHING_SOURCE_RECORD")
            self.assertEqual(by["ShiftMe.exe"]["pe_imports"][0]["resolution"],"BUNDLED_NAME_MATCH")
            self.assertEqual(data["status"],"REVIEW_REQUIRED_NOT_LICENSE_CLEARANCE")
            self.assertNotIn(str(root),str(data))
    def test_duplicate_names_and_system_presence_are_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"kernel32.dll").touch()
            self.assertEqual(classify_import("kernel32.dll",{},root)["resolution"],"SYSTEM32_PRESENT_NOT_BUNDLED")
            self.assertEqual(classify_import("api-ms-win-core-x.dll",{},root)["resolution"],"WINDOWS_API_SET_NOT_BUNDLED")
            self.assertEqual(classify_import("a.dll",{"a.dll":["a.dll","x/a.dll"]})["resolution"],"AMBIGUOUS_BUNDLED_NAMES")
            with self.assertRaises(ValueError): classify_import("../a.dll",{})
