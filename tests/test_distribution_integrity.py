import copy
import json
from pathlib import Path
import tempfile
import unittest

from tools.distribution_integrity import verify
from tools.installed_inventory import row, sha


class DistributionIntegrityTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.dest=self.root/"third-party-notices"
        for name in ("ShiftMe.exe","_internal/base_library.zip","_internal/pillow.pyd",
                     "third-party-notices/CPython/LICENSE.txt","third-party-notices/Tcl-Tk/tcl-license.terms",
                     "third-party-notices/Pillow/001-LICENSE","third-party-notices/pyinstaller/001-COPYING.txt",
                     "third-party-notices/README.txt"):
            path=self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(name.encode())
        exe=row(self.root/"ShiftMe.exe","ShiftMe.exe")
        pillow=row(self.root/"_internal/pillow.pyd","_internal/pillow.pyd")
        self.native={"schema":"shiftme-native-provenance-v1","status":"REVIEW_REQUIRED_NOT_LICENSE_CLEARANCE",
                     "summary":{"native_files":2,"exact_source_bytes":1,"unresolved_imports":0,"ambiguous_imports":0},
                     "binaries":[{**exe,"source_status":"PRODUCT_EXECUTABLE_REQUIRES_BUILD_PROVENANCE","exact_sources":[],"pe_imports":[]},
                         {**pillow,"source_status":"EXACT_SOURCE_BYTES","exact_sources":[{"component":"Pillow 1","record":"PIL/pillow.pyd","sha256":pillow["sha256"],"bytes":pillow["bytes"]}],"pe_imports":[]}]}
        self.embedded={"schema":"shiftme-embedded-payload-v1","status":"REVIEW_REQUIRED","exe_sha256":exe["sha256"],
                       "base_library_sha256":sha(self.root/"_internal/base_library.zip"),
                       "classification_counts":{"product":1,"distribution-candidate":1,"stdlib":1},
                       "pyz_modules":[{"name":"shiftme.core","classification":"product"},{"name":"PIL","classification":"distribution-candidate"}],
                       "base_library_entries":[{"classification":"stdlib"}],
                       "distribution_candidates":[{"name":"Pillow","version":"1"},{"name":"PyInstaller","version":"2"}]}
        notices=[]
        for file in sorted(self.dest.rglob("*")):
            if file.is_file() and file.parent!=self.dest:
                notices.append({"component":file.parent.name,"file":file.relative_to(self.dest).as_posix(),"sha256":sha(file)})
        self.info={"status":"NOTICE_COLLECTION_ONLY_RELEASE_REVIEW_REQUIRED","native_provenance":"native-provenance.json","embedded_payload":"embedded-payload.json",
                   "native_summary":copy.deepcopy(self.native["summary"]),"embedded_summary":copy.deepcopy(self.embedded["classification_counts"]),
                   "notices":notices,"binary_inventory":[{"path":x["path"],"sha256":x["sha256"]} for x in (exe,pillow)],
                   "distribution_notice_coverage":[{"name":"Pillow","distribution_name":"Pillow","version":"1","evidence":["embedded-inventory-candidate","exact-native-source-match"],"notice_files":["Pillow/001-LICENSE"],"missing_records":[],"status":"collected"},
                       {"name":"pyinstaller","distribution_name":"PyInstaller","version":"2","evidence":["embedded-inventory-candidate"],"notice_files":["pyinstaller/001-COPYING.txt"],"missing_records":[],"status":"collected"}],
                   "remaining_review":["Independent redistribution review required."]}
        self.write()

    def write(self):
        for name,value in (("inventory.json",self.info),("native-provenance.json",self.native),("embedded-payload.json",self.embedded)):
            (self.dest/name).write_text(json.dumps(value),encoding="utf-8")

    def test_complete_inventory_preserves_review_gaps(self):
        result=verify(self.root)
        self.assertEqual(result["notice_count"],4)
        self.assertEqual(result["native_summary"]["exact_source_bytes"],1)
        self.assertEqual(result["review_items"],[{"kind":"native-provenance","path":"ShiftMe.exe","status":"PRODUCT_EXECUTABLE_REQUIRES_BUILD_PROVENANCE"}])
        self.assertIn("NOT_REDISTRIBUTION_CLEARANCE",result["status"])

    def test_notice_changed_or_unlisted_file_rejected(self):
        notice=self.dest/"Pillow/001-LICENSE"
        original=notice.read_bytes()
        notice.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"notice digest"):
            verify(self.root)
        notice.write_bytes(original)
        (self.dest/"unlisted.txt").write_bytes(b"unlisted")
        with self.assertRaisesRegex(ValueError,"unlisted"):
            verify(self.root)

    def test_native_missing_and_embedded_digest_mismatch(self):
        self.native["binaries"].pop()
        self.write()
        with self.assertRaisesRegex(ValueError,"native inventory incomplete"):
            verify(self.root)
        self.embedded["exe_sha256"]="0"*64
        self.write()
        with self.assertRaisesRegex(ValueError,"embedded payload mismatch"):
            verify(self.root)

    def test_required_notice_coverage_cannot_be_forged(self):
        self.info["distribution_notice_coverage"][0]["notice_files"]=[]
        self.write()
        with self.assertRaisesRegex(ValueError,"distribution notice mismatch"):
            verify(self.root)

    def test_wrong_native_source_and_summary_rejected(self):
        self.native["binaries"][1]["exact_sources"][0]["sha256"]="0"*64
        self.write()
        with self.assertRaisesRegex(ValueError,"source byte mismatch"):
            verify(self.root)

    def test_duplicate_json_key_rejected(self):
        (self.dest/"inventory.json").write_text('{"status":1,"status":2}')
        with self.assertRaisesRegex(ValueError,"Duplicate evidence key"):
            verify(self.root)

    def test_new_binary_not_in_manifest_rejected(self):
        (self.root/"_internal/unknown.dll").write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError,"native inventory incomplete"):
            verify(self.root)
