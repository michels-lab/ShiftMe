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
        self.assertEqual(state["phases"],list(PHASES))
        self.assertEqual(set(state["labels"]),set(PHASES))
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


    def test_session_save_and_audition_use_existing_transactions(self):
        from shiftme.desktop_session import ProfileSession
        from shiftme.display import DisplayAdapter
        from shiftme.core import load_settings
        from shiftme.snapshots import inventory
        from shiftme.library import activation_bitmap
        applied=[]
        ident=create_theme(self.root,"Fixture",{p:scene(p,96,54) for p in PHASES})
        def factory(root,settings):
            return ProfileSession(root,settings,DisplayAdapter(root,lambda p:applied.append(p.read_bytes()),lambda:(96,54)))
        bridge=Bridge(self.root,session_factory=factory)
        self.assertTrue(bridge.dispatch({"id":1,"op":"state"})["editable"])
        result=bridge.dispatch({"id":2,"op":"save","theme":ident,"mode":"system",
                                "times":["00:00","05:00","09:00","12:00","17:00","20:00"]})
        self.assertEqual(result["backup"],{"state":"verified","count":2,"damaged":0})
        self.assertEqual(load_settings(self.root).theme,ident)
        self.assertEqual(load_settings(self.root).schedule.times[1],"05:00")
        self.assertEqual(len(inventory(self.root)[0]),2)
        before=(self.root/"settings.json").read_bytes()
        result=bridge.dispatch({"id":3,"op":"audition","theme":ident,"mode":"system","phase":"night"})
        self.assertEqual(result,{"phase":"night","confirmed":True})
        self.assertEqual(applied,[activation_bitmap(self.root,ident,"night")])
        self.assertEqual((self.root/"settings.json").read_bytes(),before)

    def test_stale_and_automatic_profile_cannot_apply(self):
        from shiftme.desktop_session import ProfileSession
        from shiftme.display import DisplayAdapter
        from dataclasses import replace
        def factory(root,settings):
            return ProfileSession(root,settings,DisplayAdapter(root,lambda _:self.fail("Unexpected desktop mutation"),lambda:(96,54)))
        save_settings(self.root,Settings())
        bridge=Bridge(self.root,session_factory=factory)
        bridge.dispatch({"id":1,"op":"state"})
        save_settings(self.root,replace(Settings(),automatic=True))
        with self.assertRaises(ValueError):
            bridge.dispatch({"id":2,"op":"audition","theme":"horizon","mode":"system","phase":"night"})
        self.assertFalse(bridge.dispatch({"id":3,"op":"state"})["editable"])
        with self.assertRaises(ValueError):
            bridge.dispatch({"id":4,"op":"save","theme":"horizon","mode":"system","times":list(Settings().schedule.times)})

    def test_backup_failure_does_not_misreport_committed_settings(self):
        from unittest.mock import patch
        from shiftme.desktop_session import ProfileSession
        from shiftme.core import load_settings
        bridge=Bridge(self.root,session_factory=lambda root,settings:ProfileSession(root,settings,None))
        bridge.dispatch({"id":1,"op":"state"})
        with patch("shiftme.desktop_session.create_generation",side_effect=OSError("fixture")):
            result=bridge.dispatch({"id":2,"op":"save","theme":"horizon","mode":"fit","times":list(Settings().schedule.times)})
        self.assertEqual(result["backup"],{"state":"pending"})
        self.assertEqual(load_settings(self.root).display_mode,"fit")
