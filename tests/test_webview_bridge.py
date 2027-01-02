import base64
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from PIL import Image
from shiftme.core import Settings,PHASES,save_settings
from shiftme.library import create_theme
from shiftme.art import scene
from shiftme.webview_bridge import Bridge,serve,MAX_REQUEST

class WebViewBridgeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_real_profile_and_six_previews_preserve_settings_and_originals(self):
        images={p:scene(p,96,54) for p in PHASES}
        ident=create_theme(self.root,"Fixture",images)
        save_settings(self.root,Settings(theme=ident))
        originals={p:p.read_bytes() for p in self.root.rglob("*.original")}
        settings=(self.root/"settings.json").read_bytes()
        bridge=Bridge(self.root)
        state=bridge.dispatch({"id":1,"op":"state"})
        self.assertEqual(state["settings"]["theme"],ident)
        self.assertEqual(len(state["themes"]),2)
        for phase in PHASES:
            result=bridge.dispatch({"id":2,"op":"preview","theme":ident,"phase":phase,
                                    "mode":"system","width":320,"height":180})
            self.assertEqual(result["phase"],phase)
            with Image.open(BytesIO(base64.b64decode(result["png"]))) as image:
                self.assertLessEqual(image.width,320)
                self.assertLessEqual(image.height,180)
        self.assertEqual((self.root/"settings.json").read_bytes(),settings)
        self.assertEqual({p:p.read_bytes() for p in originals},originals)

    def test_default_profile_not_created_and_untrusted_operations_refused(self):
        bridge=Bridge(self.root)
        self.assertEqual(bridge.dispatch({"id":1,"op":"state"})["settings"],Settings().encode())
        self.assertFalse((self.root/"settings.json").exists())
        for request in ({"id":2,"op":"apply"},{"id":2,"op":"state","path":"C:/"},
                        {"id":2,"op":"preview","theme":"../","phase":"day","mode":"system","width":320,"height":180},
                        {"id":2,"op":"preview","theme":"horizon","phase":"day","mode":"system","width":50000,"height":180}):
            with self.assertRaises(ValueError):
                bridge.dispatch(request)

    def test_invalid_profile_fails_closed(self):
        p=self.root/"settings.json"
        p.write_bytes(b"invalid")
        out=BytesIO()
        serve(self.root,BytesIO(b'{"id":1,"op":"state"}\n'),out)
        self.assertFalse(json.loads(out.getvalue())["ok"])
        self.assertEqual(p.read_bytes(),b"invalid")

    def test_bounded_framing(self):
        with self.assertRaises(ValueError):
            serve(self.root,BytesIO(b"x"*(MAX_REQUEST+1)),BytesIO())
