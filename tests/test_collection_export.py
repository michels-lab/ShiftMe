"""Collection-only sharing roundtrip with the actual receiver and native picker."""
import gc
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from shiftme.art import scene
from shiftme.collection_export import export_collection_lot
from shiftme.collection_share import shareable_themes
from shiftme.collection_transport import inspect_selection, add_selection
from shiftme.core import PHASES, LEGACY_PHASES, Schedule, Settings, load_settings, save_settings
from shiftme.library import create_theme, originals, Theme
from shiftme.recovery import verify_bundle


class ShareLotTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.root=self.base/"source"
        self.target=self.base/"target"
        self.images={p:scene(p,32,18) for p in PHASES}
        self.first=create_theme(self.root,"First world",self.images)
        self.second=create_theme(self.root,"Second world",self.images)
        self.legacy=create_theme(self.root,"Old world",{p:self.images[p] for p in LEGACY_PHASES},historical=True)
        self.state=Settings(Schedule(("00:30","05:00","08:00","12:30","18:00","21:00")),self.first,True,"fill")
        save_settings(self.root,self.state)
        self.dest=self.base/"share.zip"

    def preferences(self):
        return {p.name:p.read_bytes() for p in self.root.glob("settings*.json")}

    def test_share_selected_originals_and_import_selectively_without_preferences(self):
        before=self.preferences()
        result=export_collection_lot(self.root,(self.second,self.first),self.state,self.dest)
        self.assertEqual(result.count,2)
        self.assertEqual(result.bytes,self.dest.stat().st_size)
        with zipfile.ZipFile(self.dest) as z:
            self.assertEqual(z.namelist(),["01-Second-world.shiftme","02-First-world.shiftme"])
            for i,ident in enumerate((self.second,self.first)):
                path=self.base/f"read-{i}.shiftme"
                path.write_bytes(z.read(z.namelist()[i]))
                state,name,images=verify_bundle(path)
                self.assertEqual(state,Settings(theme=ident))
                self.assertEqual((name,images),originals(self.root,ident))
        selection=inspect_selection((self.dest,))
        self.assertEqual([p.name for p in selection.previews],["Second world","First world"])
        self.target.mkdir()
        result=add_selection(self.target,selection,Settings(),indices=(1,))
        self.assertEqual(len(result),1)
        self.assertEqual(originals(self.target,result[0].ident),("First world",self.images))
        self.assertEqual(load_settings(self.target),Settings())
        self.assertFalse((self.target/"settings.json").exists())
        self.assertEqual(self.preferences(),before)
        self.assertEqual(load_settings(self.root),self.state)

    def test_invalid_or_historical_selection_never_publishes(self):
        before=self.preferences()
        for ids in ((),(self.first,self.first),("horizon",),(self.first,self.legacy),("invalid",)):
            with self.subTest(ids=ids),self.assertRaises(ValueError):
                export_collection_lot(self.root,ids,self.state,self.dest)
            self.assertFalse(self.dest.exists())
            self.assertEqual(list(self.base.glob(".shiftme-lot-*")),[])
        self.assertEqual(self.preferences(),before)

    def test_stale_preferences_and_existing_destination_are_rejected(self):
        with self.assertRaises(ValueError):
            export_collection_lot(self.root,(self.first,),Settings(),self.dest)
        self.dest.write_bytes(b"keep existing")
        with self.assertRaises(FileExistsError):
            export_collection_lot(self.root,(self.first,),self.state,self.dest)
        self.assertEqual(self.dest.read_bytes(),b"keep existing")
        with self.assertRaises(ValueError):
            export_collection_lot(self.root,(self.first,),self.state,self.root/"inside.zip")
        self.assertFalse((self.root/"inside.zip").exists())

    def test_capacity_failure_and_final_readback_failure_leave_no_partial_zip(self):
        with patch("shiftme.collection_export.MAX_TOTAL",1):
            with self.assertRaisesRegex(ValueError,"límite"):
                export_collection_lot(self.root,(self.first,),self.state,self.dest)
        with patch("shiftme.collection_export._materialize",side_effect=ValueError("readback failed")):
            with self.assertRaisesRegex(ValueError,"readback failed"):
                export_collection_lot(self.root,(self.first,self.second),self.state,self.dest)
        self.assertFalse(self.dest.exists())
        self.assertEqual(list(self.base.glob(".shiftme-lot-*")),[])

    def test_destination_extension_and_picker_filters(self):
        with self.assertRaises(ValueError):
            export_collection_lot(self.root,(self.first,),self.state,self.base/"bad.shiftme")
        themes=(Theme("horizon","Built-in"),Theme(self.first,"First"),Theme(self.legacy,"Old",4))
        self.assertEqual(shareable_themes(themes),(themes[1],))


@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires Tk desktop")
class ShareLotUI(unittest.TestCase):
    def test_picker_selection_and_app_export(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.collection_share import SharePicker
        from ui_wait import close
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            root=base/"profile"
            images={p:scene(p,32,18) for p in PHASES}
            first=create_theme(root,"First",images)
            second=create_theme(root,"Second",images)
            active=Settings(theme=first,automatic=True)
            save_settings(root,active)
            before=(root/"settings.json").read_bytes()
            window=tk.Tk()
            app=None
            calls=[]
            try:
                app=App(window,root,adapter=calls.append,start_timer=False)
                picker=SharePicker(window,(Theme("horizon","Original"),Theme(first,"First"),Theme(second,"Second")),first)
                window.update()
                self.assertEqual(picker.list.curselection(),(0,))
                picker.set_all(False)
                self.assertEqual(str(picker.confirm_button.cget("state")),"disabled")
                picker.set_all(True)
                picker.confirm()
                self.assertEqual(picker.result,(first,second))
                dest=base/"two.zip"
                with patch("shiftme.__main__.ask_share",return_value=()), \
                     patch("shiftme.__main__.filedialog.asksaveasfilename",return_value=str(dest)) as dialog:
                    app.share_lot()
                    dialog.assert_not_called()
                self.assertFalse(dest.exists())
                with patch("shiftme.__main__.ask_share",return_value=(first,second)), \
                     patch("shiftme.__main__.filedialog.asksaveasfilename",return_value=str(dest)):
                    app.share_lot()
                self.assertEqual([p.name for p in inspect_selection((dest,)).previews],["First","Second"])
                self.assertEqual(app.settings,active)
                self.assertEqual((root/"settings.json").read_bytes(),before)
                self.assertEqual(calls,[])
            finally:
                if app is not None:
                    close(app)
                else:
                    window.destroy()
                del app,window
                gc.collect()


if __name__=="__main__":
    unittest.main()
