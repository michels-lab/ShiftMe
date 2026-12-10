import tempfile
import unittest
from pathlib import Path
import zipfile
from tools.package_payload_inventory import owner,modules,zip_modules,safe_entry

class PayloadInventoryTests(unittest.TestCase):
    def test_classifies_only_explicit_candidates(self):
        packages={"PIL":["Pillow"],"mixed":["a","b"]}
        self.assertEqual(owner("shiftme.core",packages,{"json"})["classification"],"product")
        self.assertEqual(owner("json.decoder",packages,{"json"})["classification"],"stdlib")
        self.assertEqual(owner("PIL.Image",packages,{"json"})["candidates"],["Pillow"])
        self.assertEqual(owner("mixed.x",packages,{"json"})["candidates"],["a","b"])
        self.assertEqual(owner("unknown.x",packages,{"json"})["classification"],"unclassified")
        self.assertEqual(owner("pyi_rth_tkinter",packages,{"json"})["classification"],"bootloader-runtime")
    def test_base_library_inventory_and_path_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"base.zip"
            with zipfile.ZipFile(path,"w") as z:
                z.writestr("json/__init__.pyc",b"fixture")
                z.writestr("PIL/Image.pyc",b"fixture")
            rows=zip_modules(path,{"PIL":["Pillow"]},{"json"})
            self.assertEqual({r["module"] for r in rows},{"json","PIL.Image"})
            with zipfile.ZipFile(path,"a") as z: z.writestr("../private.pyc",b"fixture")
            with self.assertRaises(ValueError): zip_modules(path,{},set())
        for name in ("../x","C:/x","/x","a\\b","", "x"*513):
            with self.assertRaises(ValueError): safe_entry(name)
    def test_no_unbounded_inventory(self):
        with self.assertRaises(ValueError): modules(range(20001),{},set())
