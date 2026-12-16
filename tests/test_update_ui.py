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


    def test_update_consent_is_revoked_by_pause_and_discarded_once(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from shiftme.core import Settings,save_settings,load_settings
        from shiftme.updates import Release
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            save_settings(root,Settings(automatic=True))
            window=tk.Tk()
            app=None
            try:
                app=App(window,root,adapter=lambda _:None,start_timer=False)
                prepared=object()
                def confirmation(title,*args,**kwargs):
                    self.assertTrue(app._archive_active)
                    if title=="Instalador verificado":
                        app.pause()
                    return True
                with patch("shiftme.__main__.filedialog.askopenfilename",return_value="fixture.exe"), \
                     patch("shiftme.__main__.filedialog.asksaveasfilename",return_value="fixture.shiftmelibrary"), \
                     patch("shiftme.__main__.messagebox.askyesno",side_effect=confirmation), \
                     patch("shiftme.__main__.prepare_update",return_value=prepared), \
                     patch("shiftme.__main__.discard_update") as discard, \
                     patch.object(app,"run_archive_job",side_effect=lambda operation,**kw:operation(None)):
                    app.install_update(Release("available"))
                    discard.assert_called_once_with(root,prepared)
                self.assertFalse(app._archive_active)
                self.assertFalse(load_settings(root).automatic)
                self.assertIsNone(app.prepared_update)
                self.assertFalse(app.closing)
            finally:
                if app is not None: close_app(app)
                else: window.destroy()
                del app,window
                gc.collect()

    def test_update_final_refusal_and_acceptance_have_distinct_ownership(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from shiftme.updates import Release
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            window=tk.Tk()
            app=None
            try:
                app=App(window,root,adapter=lambda _:None,start_timer=False)
                prepared=object()
                with patch("shiftme.__main__.filedialog.askopenfilename",return_value="fixture.exe"), \
                     patch("shiftme.__main__.filedialog.asksaveasfilename",return_value="fixture.shiftmelibrary"), \
                     patch("shiftme.__main__.messagebox.askyesno",side_effect=[True,False,True,True]), \
                     patch("shiftme.__main__.prepare_update",return_value=prepared), \
                     patch("shiftme.__main__.discard_update") as discard, \
                     patch.object(app,"run_archive_job",side_effect=lambda operation,**kw:operation(None)), \
                     patch.object(app,"quit") as quit_app:
                    app.install_update(Release("available"))
                    discard.assert_called_once_with(root,prepared)
                    quit_app.assert_not_called()
                    self.assertIsNone(app.prepared_update)
                    app.install_update(Release("available"))
                    discard.assert_called_once_with(root,prepared)
                    quit_app.assert_called_once_with()
                    self.assertIs(app.prepared_update,prepared)
                    self.assertFalse(app._archive_active)
            finally:
                if app is not None: close_app(app)
                else: window.destroy()
                del app,window
                gc.collect()


    def test_explicit_download_choice_requires_confirmation_and_no_local_file(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from shiftme.updates import Release,RELEASES
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            window=tk.Tk()
            app=None
            try:
                app=App(window,root,adapter=lambda _:None,start_timer=False)
                update=Release("available","0.3.0",RELEASES+"/tag/v0.3.0","ShiftMe-Setup-v0.3.0.exe","a"*64,1048576)
                app.updates.result=update
                app.updates.open()
                self.assertEqual(str(app.updates.download_button.cget("state")),"disabled")
                prepared=object()
                with patch("shiftme.update_ui.SIGNER_SHA256","b"*64), \
                     patch("shiftme.__main__.filedialog.askopenfilename") as local, \
                     patch("shiftme.__main__.filedialog.asksaveasfilename",return_value="fixture.shiftmelibrary"), \
                     patch("shiftme.__main__.messagebox.askyesno",side_effect=[False,True,False]) as confirm, \
                     patch("shiftme.__main__.prepare_update",return_value=prepared) as prepare, \
                     patch("shiftme.__main__.discard_update") as discard, \
                     patch.object(app,"run_archive_job",side_effect=lambda operation,**kw:operation(None)):
                    from dataclasses import replace
                    app.updates.result=replace(update,asset_name="ShiftMe-Setup.exe")
                    app.updates.render()
                    self.assertEqual(str(app.updates.download_button.cget("state")),"disabled")
                    self.assertEqual(str(app.updates.install_button.cget("state")),"disabled")
                    self.assertIn("instalador oficial",app.updates.status.get())
                    app.updates.request_install(download=True)
                    prepare.assert_not_called()
                    app.updates.result=update
                    app.updates.render()
                    self.assertEqual(str(app.updates.download_button.cget("state")),"normal")
                    app.updates.download_button.invoke()
                    prepare.assert_not_called()
                    app.updates.open()
                    app.updates.download_button.invoke()
                    prepare.assert_called_once_with(root,update,None,"fixture.shiftmelibrary",progress=None)
                    discard.assert_called_once_with(root,prepared)
                    local.assert_not_called()
                    self.assertIn("1.0 MiB",confirm.call_args_list[0].args[1])
                self.assertFalse(app.closing)
            finally:
                if app is not None: close_app(app)
                else: window.destroy()
                del app,window
                gc.collect()
