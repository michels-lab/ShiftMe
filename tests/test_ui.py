import os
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
            finally:
                win.destroy()
