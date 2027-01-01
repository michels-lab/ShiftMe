from ui_wait import close as close_app
import os
import gc
import weakref
import unittest
import tempfile
from pathlib import Path
from shiftme.about import asset_image,load_profile,ASSET_HASHES,glyph,NETWORKS

class AboutAssets(unittest.TestCase):
    def test_approved_assets_and_social_glyphs(self):
        self.assertEqual(load_profile()["studioSlogan"],"TOOLS WITH IDENTITY.")
        for name in ASSET_HASHES:
            image=asset_image(name,(180,180))
            self.assertGreater(min(image.size),10)
        for name,_ in NETWORKS:
            icon=glyph(name)
            self.assertEqual(icon.size,(34,34))
            self.assertIsNotNone(icon.getbbox())
    def test_modified_asset_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            name=next(iter(ASSET_HASHES))
            (Path(tmp)/name).write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                asset_image(name,(180,180),tmp)

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires actual Tk display")
class AboutRuntime(unittest.TestCase):
    def test_about_at_two_sizes_and_canonical_contact_targets(self):
        import tkinter as tk
        from shiftme.about import About
        from shiftme import __version__
        from shiftme.__main__ import App
        with tempfile.TemporaryDirectory() as tmp:
            win=tk.Tk()
            try:
                app=App(win,Path(tmp),adapter=lambda _:None,start_timer=False)
                for size in ("680x720","840x740"):
                    win.geometry(size); win.update()
                    called=[]
                    dialog=About(win,opener=called.append)
                    try:
                        win.update()
                        self.assertTrue(dialog.validate_layout())
                        self.assertIs(dialog.portrait.master,dialog.studio_logo.master)
                        self.assertIs(dialog.author_name.master,dialog.portrait.master)
                        self.assertIs(dialog.studio_name.master,dialog.portrait.master)
                        texts=[w.cget("text") for w in dialog.required if "text" in w.keys()]
                        self.assertTrue(any(__version__ in text for text in texts))
                        for button in dialog.links: button.invoke()
                        profile=dialog.profile
                        self.assertEqual(called,[profile[k] if k!="email" else "mailto:"+profile[k] for _,k in NETWORKS])
                    finally:
                        dialog.close()
                        self.assertTrue(dialog.closed)
                        self.assertEqual(dialog.photos,[])
                    ref=weakref.ref(dialog)
                    del dialog
                    gc.collect()
                    self.assertIsNone(ref())
                from unittest.mock import patch
                with patch.object(About,"validate_layout",side_effect=AssertionError("runtime QA must not gate opening")) as check:
                    app.about()
                    first=app.about_dialog
                    app.about()
                    self.assertIs(app.about_dialog,first)
                    check.assert_not_called()
                del first
                win.update()
                self.assertTrue(app.about_dialog.validate_layout())
                app.about_dialog.close()
                self.assertIsNone(app.about_dialog)
                app.about(); win.update()
                self.assertTrue(app.about_dialog.validate_layout())
            finally:
                close_app(app)
                del app,win
                gc.collect()  # Tk roots must be collected on their owner thread before native worker tests.
