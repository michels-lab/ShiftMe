import os
import gc
import tempfile
import unittest
from pathlib import Path

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class UISmoke(unittest.TestCase):
    def test_preview_schedule_and_opt_in(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.core import load_settings
        with tempfile.TemporaryDirectory() as tmp:
            win=tk.Tk()
            calls=[]
            try:
                app=App(win,Path(tmp),adapter=calls.append,start_timer=False)
                win.update()
                self.assertGreater(app.preview.winfo_width(),100)
                self.assertTrue(app.preview.cget("image"))
                self.assertEqual(calls,[])
                app.preview_phase.set("Noche")
                app.show_preview()
                win.update()
                app.enabled.set(True)
                self.assertTrue(app.save())
                self.assertTrue(load_settings(tmp).automatic)
                app.apply()
                self.assertEqual(len(calls),1)
                self.assertTrue(calls[0].is_file())
                from shiftme.library import create_theme
                from shiftme.art import scene
                from shiftme.core import PHASES
                ident=create_theme(tmp,"Test gallery",{p:scene(p,32,18) for p in PHASES})
                app.refresh_gallery(ident)
                app.select_phase("dusk")
                win.update()
                self.assertEqual(app.selected_theme(),ident)
                self.assertTrue(app.preview.cget("image"))
                self.assertTrue(app.save())
                app.display.size=lambda:(128,96)
                app.display_var.set("Rellenar")
                app.show_preview()
                self.assertTrue(app.save())
                self.assertEqual(load_settings(tmp).display_mode,"fill")
                app.apply()
                self.assertEqual(calls[-1].parent.name,"display")
                app.pause()
                self.assertFalse(load_settings(tmp).automatic)
                self.assertIn("Pausado",app.live.get())
                self.assertEqual(load_settings(tmp).theme,ident)
                self.assertEqual(len(calls),2)
            finally:
                app.quit()
                del app,win
                gc.collect()
