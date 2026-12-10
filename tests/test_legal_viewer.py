import gc
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from shiftme.legal import EULA_DIGESTS,catalog,document_text,relative_parts
from tools.build_windows_setup import approved_licenses

ROOT=Path(__file__).resolve().parents[1]

class LocalDocuments(unittest.TestCase):
    def test_bilingual_text_matches_exact_owner_approval(self):
        approved=approved_licenses(ROOT)
        self.assertEqual(approved["localized_sha256"],EULA_DIGESTS)
        docs,_=catalog(ROOT)
        self.assertIn("Acuerdo de licencia",document_text(docs[0]))
        self.assertIn("End User License Agreement",document_text(docs[1]))
        self.assertEqual(len(docs),2)

    def test_manifest_verified_and_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/"third-party-notices"/"Example"
            folder.mkdir(parents=True)
            notice=folder/"LICENSE.txt"
            raw=b"Upstream legal notice"
            notice.write_bytes(raw)
            row={"component":"Example","file":"Example/LICENSE.txt","sha256":hashlib.sha256(raw).hexdigest()}
            manifest=folder.parent/"inventory.json"
            manifest.write_text(json.dumps({"notices":[row]}),encoding="utf-8")
            docs,status=catalog(root)
            self.assertEqual(len(docs),3)
            self.assertEqual(document_text(docs[2]),raw.decode())
            self.assertIn("1 avisos",status)
            notice.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                document_text(docs[2])
            manifest.write_text(json.dumps({"notices":[row,{**row,"file":"Example/../secret.txt"}]}),encoding="utf-8")
            docs,status=catalog(root)
            self.assertEqual(len(docs),2)
            self.assertIn("no verificable",status)
            for relative in ("../secret.txt","C:/secret.txt","//host/share","Example\\secret.txt","Example/./LICENSE.txt"):
                with self.assertRaises(ValueError):
                    relative_parts(relative)

    def test_unavailable_documents_not_substituted(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs,status=catalog(Path(tmp))
            self.assertEqual(len(docs),2)
            self.assertIn("no incluidos",status)
            with self.assertRaises(FileNotFoundError):
                document_text(docs[0])

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires actual Tk display")
class LocalViewerRuntime(unittest.TestCase):
    def test_about_opens_single_read_only_bilingual_viewer(self):
        import tkinter as tk
        from shiftme.about import About
        win=tk.Tk()
        dialog=None
        try:
            win.geometry("680x720")
            win.update()
            dialog=About(win)
            self.assertTrue(dialog.validate_layout())
            dialog.legal_button.invoke()
            viewer=dialog.legal_window
            win.update()
            self.assertTrue(viewer.winfo_ismapped())
            self.assertEqual(str(viewer.document_text["state"]),"disabled")
            self.assertIn("Acuerdo de licencia",viewer.document_text.get("1.0","end"))
            viewer.document_choice.current(1)
            viewer.document_choice.event_generate("<<ComboboxSelected>>")
            win.update()
            self.assertIn("End User License Agreement",viewer.document_text.get("1.0","end"))
            self.assertIn(EULA_DIGESTS["en"],viewer.document_status.cget("text"))
            self.assertIs(dialog.open_legal(),viewer)
            viewer.destroy()
            self.assertIsNot(dialog.open_legal(),viewer)
            dialog.close()
            self.assertTrue(dialog.closed)
        finally:
            if dialog is not None and not dialog.closed:
                dialog.close()
            win.destroy()
            del dialog,win
            gc.collect()
