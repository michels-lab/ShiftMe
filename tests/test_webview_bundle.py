import tempfile
from pathlib import Path
import unittest
from tools.stage_webview_bundle import stage,verify,MANIFEST

class NativeBundleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.host=root/"host"
        self.engine=root/"engine"
        self.out=root/"bundle"
        self.host.mkdir()
        self.engine.mkdir()
        (self.host/"frontend").mkdir()
        for path in ("ShiftMeWebView.exe","ShiftMeWebView.dll","ShiftMeWebView.runtimeconfig.json",
                     "frontend/index.html","frontend/app.js"):
            (self.host/path).write_bytes(path.encode())
        (self.engine/"ShiftMeEngine.exe").write_bytes(b"engine")

    def test_exact_normal_entrypoint_and_no_source_mutation(self):
        data=stage(self.host,self.engine,self.out)
        self.assertEqual(data,verify(self.out))
        self.assertTrue((self.host/"ShiftMeWebView.exe").exists())
        self.assertFalse((self.out/"ShiftMeWebView.exe").exists())
        self.assertEqual((self.out/"ShiftMe.exe").read_bytes(),b"ShiftMeWebView.exe")
        self.assertEqual((self.out/"engine/ShiftMeEngine.exe").read_bytes(),b"engine")
        with self.assertRaises(FileExistsError):stage(self.host,self.engine,self.out)
        self.assertEqual(data,verify(self.out))

    def test_extra_or_modified_payload_rejected(self):
        stage(self.host,self.engine,self.out)
        stale=self.out/"stale.dll"
        stale.write_bytes(b"extra")
        with self.assertRaises(ValueError):verify(self.out)
        stale.unlink()
        (self.out/"engine/ShiftMeEngine.exe").write_bytes(b"tampered")
        with self.assertRaises(ValueError):verify(self.out)

    def test_tk_payload_rejected(self):
        (self.engine/"_tkinter.pyd").write_bytes(b"forbidden")
        with self.assertRaises(ValueError):stage(self.host,self.engine,self.out)

    def test_incomplete_and_overlapping_input_rejected(self):
        with self.assertRaises(ValueError):stage(self.host,self.engine,self.host/"nested")
        (self.host/"ShiftMeWebView.exe").unlink()
        with self.assertRaises(ValueError):stage(self.host,self.engine,self.out)

if __name__=="__main__":unittest.main()
