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


    def test_real_panel_recovers_from_late_check_without_old_installer(self):
        import tkinter as tk
        from shiftme.update_ui import UI_CHECK_SECONDS
        from shiftme.__main__ import App
        from shiftme.updates import Release,RELEASES
        with tempfile.TemporaryDirectory() as tmp:
            window=tk.Tk()
            app=None
            blocked=Event()
            started=Event()
            now=[0.]
            try:
                app=App(window,Path(tmp),adapter=lambda _:None,start_timer=False)
                ui=app.updates
                def check():
                    started.set()
                    blocked.wait(30)
                    return Release("available","0.3.0",RELEASES+"/tag/v0.3.0")
                ui.clock=lambda:now[0]
                ui.check=check
                ui.open()
                self.assertTrue(ui.start())
                self.assertTrue(started.wait(2))
                now[0]=UI_CHECK_SECONDS+1
                end=time.monotonic()+2
                while ui.running and time.monotonic()<end:
                    window.update()
                    time.sleep(.02)
                self.assertFalse(ui.running)
                self.assertIn("tiempo permitido",ui.status.get())
                self.assertTrue(ui.pending)
                self.assertEqual(str(ui.check_button.cget("state")),"disabled")
                ui.close_dialog()
                ui.open()
                self.assertIn("conexión anterior",ui.status.get())
                blocked.set()
                end=time.monotonic()+3
                while ui.pending and time.monotonic()<end:
                    window.update()
                    time.sleep(.02)
                self.assertFalse(ui.pending)
                self.assertEqual(ui.result.state,"timeout")
                self.assertEqual(str(ui.check_button.cget("state")),"normal")
                self.assertEqual(str(ui.download_button.cget("state")),"disabled")
                ui.check=lambda:Release("rate_limited")
                self.assertTrue(ui.start())
                end=time.monotonic()+3
                while ui.pending and time.monotonic()<end:
                    window.update()
                    time.sleep(.02)
                self.assertIn("limitó las consultas",ui.status.get())
            finally:
                blocked.set()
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


class UpdateDeadlineState(unittest.TestCase):
    """State-machine regression independent of a GUI or network."""
    def test_elapsed_check_cannot_enable_stale_result_or_start_second_worker(self):
        from queue import Queue
        from types import SimpleNamespace
        from shiftme.update_ui import UpdateUI,UI_CHECK_SECONDS
        from shiftme.updates import Release,RELEASES
        ui=UpdateUI.__new__(UpdateUI)
        clock=[0.]
        renders=[]
        ui.closed=False
        ui.running=ui.pending=True
        ui.deadline=UI_CHECK_SECONDS
        ui.clock=lambda:clock[0]
        ui.queue=Queue()
        ui.window=SimpleNamespace(after=lambda *args:"poll-receipt")
        ui.after=None
        ui.render=lambda:renders.append((ui.result.state,ui.running,ui.pending))
        ui.result=None
        ui.install=lambda *args: self.fail("Late update reached install")
        clock[0]=UI_CHECK_SECONDS+1
        ui.poll()
        self.assertFalse(ui.running)
        self.assertTrue(ui.pending)
        self.assertEqual(ui.result.state,"timeout")
        self.assertFalse(ui.start())
        self.assertFalse(ui.can_install())
        ui.queue.put(Release("available","0.3.0",RELEASES+"/tag/v0.3.0",
                      "ShiftMe-Setup-v0.3.0.exe","a"*64,100))
        ui.poll()
        self.assertEqual(ui.result.state,"timeout")
        self.assertFalse(ui.pending)
        self.assertFalse(ui.can_install())
        self.assertIsNone(ui.after)
        self.assertEqual(renders,[("timeout",False,True),("timeout",False,False)])
