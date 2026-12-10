from ui_wait import close as close_app
import gc
import os
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class UpdateUIRuntime(unittest.TestCase):
    def test_header_dialog_nonblocking_throttle_and_consent(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.updates import Release,auto_enabled,RELEASES
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); window=tk.Tk(); app=None
            release=Event()
            started=Event()
            calls=[]
            now=[100.]
            try:
                app=App(window,root,adapter=lambda _:None,start_timer=False)
                ui=app.updates
                def check():
                    calls.append(1); started.set()
                    release.wait(5)
                    return Release("available","0.3.0",RELEASES+"/tag/v0.3.0")
                ui.check=check; ui.clock=lambda:now[0]
                for size in ("680x720","840x740"):
                    window.geometry(size); window.update()
                    self.assertTrue(ui.button.winfo_ismapped())
                    self.assertLessEqual(ui.button.winfo_rootx()+ui.button.winfo_width(),window.winfo_rootx()+window.winfo_width())
                ui.maybe_auto()
                self.assertFalse(ui.running)
                ui.button.invoke(); window.update()
                self.assertIn("Todavía",ui.status.get())
                self.assertTrue(ui.start())
                self.assertTrue(started.wait(2))
                self.assertFalse(ui.start())
                self.assertIn("Buscando",ui.status.get())
                observed=[]
                window.after(30,lambda:observed.append("gui-responsive"))
                end=time.monotonic()+1
                while not observed and time.monotonic()<end:
                    window.update(); time.sleep(.01)
                self.assertEqual(observed,["gui-responsive"])
                release.set()
                end=time.monotonic()+3
                while ui.running and time.monotonic()<end:
                    window.update(); time.sleep(.02)
                self.assertFalse(ui.running)
                self.assertIn("0.3.0",ui.status.get())
                self.assertIn("firmante aprobado",ui.status.get())
                self.assertFalse(ui.start())
                ui.choice.set(True); ui.change_consent()
                self.assertTrue(auto_enabled(root))
                ui.maybe_auto()
                self.assertEqual(len(calls),1)
                now[0]+=6*60*60
                ui.maybe_auto()
                self.assertTrue(ui.running)
                ui.close_dialog()
                self.assertIsNone(ui.dialog)
                ui.open(); window.update()
                ui.choice.set(False); ui.change_consent()
                self.assertFalse(auto_enabled(root))
            finally:
                release.set()
                if app is not None: close_app(app)
                else: window.destroy()
                del app,window
                gc.collect()
