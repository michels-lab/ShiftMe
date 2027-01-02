import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tools.stage_webview_bundle import stage,verify,digest,MANIFEST
from tools.native_notice_bundle import attach,verify_packaged,FOLDER

class NoticeBundleTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        host=self.root/"host";engine=self.root/"engine";self.raw=self.root/"raw"
        (host/"frontend").mkdir(parents=True);engine.mkdir()
        for name in ("ShiftMeWebView.exe","ShiftMeWebView.dll","ShiftMeWebView.runtimeconfig.json","frontend/index.html","frontend/app.js"):
            (host/name).write_bytes(name.encode())
        (engine/"ShiftMeEngine.exe").write_bytes(b"engine")
        self.before=stage(host,engine,self.raw)
        self.evidence=self.root/"evidence";self.evidence.mkdir()
        self.out=self.root/"final"
        notices=self.evidence/"notices";notices.mkdir()
        rows=[]
        for name in ("CPython","Pillow","pyinstaller"):
            path=notices/name/"LICENSE.txt";path.parent.mkdir()
            path.write_bytes((name+" test fixture notice").encode())
            rows.append({"component":name,"file":name+"/LICENSE.txt","sha256":digest(path)})
        binaries=[{"path":p,**v} for p,v in self.before["files"].items() if Path(p).suffix in (".exe",".dll",".pyd")]
        summary={"native_files":len(binaries),"unresolved_imports":0,"ambiguous_imports":0}
        self.write("native-provenance.json",{"binaries":binaries,"summary":summary})
        self.write("python-embedded.json",{"classification_counts":{}})
        self.report={"schema":"shiftme-native-distribution-evidence-v1","status":"REVIEW_REQUIRED_NOT_REDISTRIBUTION_CLEARANCE",
            "bundle_manifest_sha256":digest(self.raw/MANIFEST),"native_summary":summary,"notice_files":rows,"embedded_summary":{}}
        self.write("native-distribution.json",self.report)

    def write(self,name,data):
        (self.evidence/name).write_text(json.dumps(data),encoding="utf-8")

    def test_payload_unchanged_and_notices_in_final_manifest(self):
        receipt=attach(self.raw,self.evidence,self.out)
        self.assertEqual(verify(self.raw),self.before)
        self.assertEqual(verify_packaged(self.out),receipt)
        self.assertEqual(receipt["notice_count"],3)
        self.assertIn(FOLDER+"/notices/CPython/LICENSE.txt",verify(self.out)["files"])
        (self.out/FOLDER/"notices/CPython/LICENSE.txt").write_text("tampered")
        with self.assertRaises(ValueError):verify_packaged(self.out)

    def test_wrong_source_and_unknown_notice_fail_before_copy(self):
        self.report["bundle_manifest_sha256"]="0"*64;self.write("native-distribution.json",self.report)
        with self.assertRaises(ValueError):attach(self.raw,self.evidence,self.out)
        self.assertFalse(self.out.exists())
        self.report["bundle_manifest_sha256"]=digest(self.raw/MANIFEST);self.write("native-distribution.json",self.report)
        (self.evidence/"notices"/"extra.txt").write_text("unknown")
        with self.assertRaises(ValueError):attach(self.raw,self.evidence,self.out)
        self.assertFalse(self.out.exists())

    def test_unresolved_imports_block_attachment(self):
        self.report["native_summary"]["unresolved_imports"]=1;self.write("native-distribution.json",self.report)
        with self.assertRaises(ValueError):attach(self.raw,self.evidence,self.out)
        self.assertFalse(self.out.exists())
