from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from shiftme.art import scene
from shiftme.core import PHASES,Settings,load_settings,save_settings
from shiftme.library import create_theme,originals,gallery_snapshot
from shiftme.runtime_session import RuntimeProfileSession
from shiftme.webview_bridge import Bridge
from shiftme.native_draft import NativeDraft

class NativeDraftTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"profile"
        self.images={p:scene(p,32,18) for p in PHASES}
        self.ident=create_theme(self.root,"Original",self.images)
        save_settings(self.root,Settings(theme=self.ident))
        self.session=RuntimeProfileSession(self.root,load_settings(self.root),None)
        self.addCleanup(self.session.close)
        self.editor=NativeDraft(self.session)

    def test_cancel_has_no_permanent_effect(self):
        before={p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertTrue(self.editor.begin(self.ident)["complete"])
        self.editor.clear("dawn")
        self.editor.cancel()
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_duplicate_swap_and_commit_preserve_source_and_settings(self):
        before=load_settings(self.root)
        self.editor.begin(self.ident)
        self.editor.swap("dawn","night")
        result=self.editor.commit("Nueva copia")
        self.assertNotEqual(result["id"],self.ident)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)
        expected=dict(self.images)
        expected["dawn"],expected["night"]=expected["night"],expected["dawn"]
        self.assertEqual(originals(self.root,result["id"])[1],expected)
        self.assertEqual(load_settings(self.root),before)
        self.assertEqual(result["backup"]["state"],"verified")

    def test_six_selected_images_required_and_validated(self):
        self.editor.begin()
        with self.assertRaises(ValueError):self.editor.commit("Incomplete")
        for phase in PHASES:
            path=self.root.parent/(phase+".bmp")
            path.write_bytes(self.images[phase])
            result=self.editor.pick(phase,path)
        self.assertTrue(result["complete"])
        result=self.editor.commit("Six images")
        self.assertEqual(originals(self.root,result["id"])[1],self.images)
        self.assertEqual(load_settings(self.root).theme,self.ident)

    def test_invalid_image_and_changed_settings_fail_closed(self):
        self.editor.begin(self.ident)
        before=self.editor.view()
        bad=self.root.parent/"bad.png"
        bad.write_bytes(b"not an image")
        with self.assertRaises((OSError,ValueError)):self.editor.pick("day",bad)
        self.assertEqual(self.editor.view(),before)
        from dataclasses import replace
        save_settings(self.root,replace(self.session.settings,display_mode="fit"))
        gallery_before=gallery_snapshot(self.root)
        files_before={p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with self.assertRaises(ValueError):self.editor.commit("Stale")
        self.assertEqual(gallery_snapshot(self.root),gallery_before)
        self.assertEqual({p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()},files_before)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)

    def test_bridge_readonly_rejects_editor_and_commit_refreshes_gallery(self):
        readonly=Bridge(self.root)
        readonly.dispatch({"id":1,"op":"state"})
        with self.assertRaises(ValueError):readonly.dispatch({"id":2,"op":"draft_begin","source":self.ident})
        bridge=Bridge(self.root,session_factory=lambda r,s:self.session)
        bridge.dispatch({"id":1,"op":"state"})
        bridge.dispatch({"id":2,"op":"draft_begin","source":self.ident})
        result=bridge.dispatch({"id":3,"op":"draft_commit","name":"Bridge copy"})
        self.assertIn(result["id"],[x["id"] for x in result["themes"]])
        self.assertEqual(load_settings(self.root).theme,self.ident)
