"""One lock for validation/publication, one owner for pause/save/repair."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from threading import Event,get_ident
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import create_theme
from shiftme.locking import exclusive,BusyError

class ProfileTransaction(unittest.TestCase):
    def test_validation_holds_the_same_lock_and_cannot_publish_invalid_theme(self):
        from shiftme import library
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Six",{p:scene(p,32,18) for p in PHASES})
            new=Settings(theme=ident,automatic=True)
            actual=library.require_complete
            calls=[]
            def verify(folder,theme):
                with self.assertRaises(BusyError):
                    with exclusive(root/"settings.lock"):
                        self.fail("profile lock was released before validation")
                calls.append(theme)
                actual(folder,theme)
            with patch.object(library,"require_complete",side_effect=verify):
                self.assertEqual(save_settings(root,new,expected=Settings(),validate_theme=True),new)
                self.assertEqual(save_settings(root,new,expected=new,validate_theme=True,write=False),new)
            self.assertEqual(calls,[ident,ident])
            before=(root/"settings.json").read_bytes()
            (root/"themes"/ident/"night.bmp").write_bytes(b"damaged")
            with self.assertRaises(ValueError):
                save_settings(root,new,expected=new,validate_theme=True)
            self.assertEqual((root/"settings.json").read_bytes(),before)
            paused=Settings(theme=ident,automatic=False)
            self.assertEqual(save_settings(root,paused,expected=new),paused)
            self.assertEqual(load_settings(root),paused)
    def test_readonly_validation_cannot_publish_or_ignore_stale_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); on=Settings(automatic=True)
            with self.assertRaisesRegex(ValueError,"Read-only"):
                save_settings(root,on,expected=Settings(),validate_theme=True,write=False)
            self.assertFalse((root/"settings.json").exists())
            save_settings(root,on)
            with self.assertRaisesRegex(ValueError,"Settings changed"):
                save_settings(root,Settings(),expected=Settings(),validate_theme=True,write=False)

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class ProfileUI(unittest.TestCase):
    def test_pause_during_validation_wins_and_owns_deferred_write(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme import library
        from ui_wait import close
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            entered=Event(); release=Event(); observations=[]
            ident=create_theme(root,"Six",{p:scene(p,32,18) for p in PHASES})
            actual=library.require_complete
            ui=get_ident()
            def verify(folder,theme):
                observations.append(("worker",get_ident()!=ui))
                entered.set()
                if not release.wait(5): raise RuntimeError("Tk blocked")
                actual(folder,theme)
            try:
                app=App(win,root,adapter=lambda p:self.fail("No native writes"),start_timer=False)
                def interrupt():
                    if not entered.is_set():
                        win.after(20,interrupt); return
                    try:
                        app.pause()
                        observations.append(("paused",not app.settings.automatic))
                        app.resume()
                        observations.append(("resume-refused",not app.settings.automatic))
                    finally:
                        release.set()
                win.after(100,interrupt)
                with patch.object(library,"require_complete",side_effect=verify):
                    self.assertFalse(app.commit(Settings(theme=ident,automatic=True)))
                self.assertEqual(observations,[("worker",True),("paused",True),("resume-refused",True)])
                self.assertEqual(load_settings(root),Settings(theme=ident,automatic=False))
                self.assertEqual(app._saved_settings,app.settings)
                self.assertFalse(app._archive_active)
                self.assertIn("pausada",app.status.get())
            finally:
                release.set()
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()
