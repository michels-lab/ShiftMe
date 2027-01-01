"""Real Tk regression; hosted Windows suite enables SHIFTME_UI_SMOKE."""
import gc
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class RealWindowPerformance(unittest.TestCase):
    def test_repeated_hide_restore_keeps_rendered_image_and_defers_phase(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.wallpaper_engine import render_preview
        from ui_wait import until,preview,close
        with tempfile.TemporaryDirectory() as temp:
            win=tk.Tk()
            app=None
            renders=[]
            def render(root,request,gate):
                renders.append(request.phase)
                return render_preview(root,request,gate)
            try:
                with patch("shiftme.__main__.render_preview",side_effect=render):
                    app=App(win,Path(temp),adapter=lambda _:self.fail("Preview applied wallpaper"),start_timer=False)
                    app.select_phase("noon")
                    preview(app)
                    before=app.photo
                    self.assertIsNotNone(before)
                    n=len(renders)
                    for _ in range(5):
                        win.withdraw()
                        until(win,lambda:not app._preview_lifecycle.visible)
                        win.deiconify()
                        until(win,lambda:app._preview_lifecycle.visible)
                        preview(app)
                        self.assertIs(app.photo,before)
                    self.assertEqual(len(renders),n)
                    win.withdraw()
                    until(win,lambda:not app._preview_lifecycle.visible)
                    app.select_phase("night"); win.update()
                    self.assertEqual(len(renders),n)
                    self.assertFalse(app._preview_job.busy)
                    win.deiconify()
                    until(win,lambda:app._preview_lifecycle.visible)
                    preview(app)
                    self.assertEqual(renders[n:],["night"])
                    self.assertIsNot(app.photo,before)
                    self.assertFalse((Path(temp)/"settings.json").exists())
                    app.show_page("library")
                    until(win,lambda:not app._preview_lifecycle.visible)
                    app.select_phase("day"); win.update()
                    self.assertFalse(app._preview_job.busy)
                    app.show_page("home")
                    until(win,lambda:app._preview_lifecycle.visible)
                    preview(app)
                    self.assertEqual(renders[-1],"day")
                    del before
            finally:
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_page_swap_preserves_parent_mapping_and_coalesces_native_repaint(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import close,until
        with tempfile.TemporaryDirectory() as temp:
            win=tk.Tk(); app=None
            try:
                app=App(win,Path(temp),adapter=lambda _:self.fail("Navigation applied wallpaper"),start_timer=False)
                win.update()
                self.assertTrue(app.home_page.winfo_ismapped())
                parent_events=[]
                app.home_page.bind("<Unmap>",lambda e:parent_events.append("unmap")
                    if e.widget is app.home_page else None,add="+")
                with patch("shiftme.__main__.invalidate_window_tree") as native:
                    app.show_page("schedule")
                    app.show_page("home")
                    app.show_page("schedule")
                    until(win,lambda:app.controls.winfo_ismapped() and not app.hero.winfo_ismapped())
                    win.update()
                    self.assertEqual(parent_events,[])
                    self.assertTrue(all(entry.winfo_ismapped() for _,entry in app.time_widgets))
                    if os.name=="nt":
                        self.assertGreaterEqual(native.call_count,1)
                        self.assertIsNone(app._repaint_after)
                    app.show_page("library")
                    until(win,lambda:app.library_page.winfo_ismapped())
                    self.assertTrue(all(b.winfo_ismapped() for b in app.library_actions.values()))
                    self.assertEqual(parent_events,["unmap"])
                    app.show_page("home")
                    until(win,lambda:app.hero.winfo_ismapped())
                    self.assertTrue(all(b.winfo_ismapped() for b in app.phase_buttons.values()))
            finally:
                if app is not None:close(app)
                else:win.destroy()
                del app,win
                gc.collect()

    def test_splash_actual_widget_geometry_and_worker_driven_completion(self):
        import tkinter as tk
        from shiftme.splash import StartupSplash
        from shiftme.archive_preview import PreviewCancelled
        win=tk.Tk(); splash=None
        try:
            splash=StartupSplash(win); win.update()
            for widget in (splash.studio,splash.mark,splash.status,splash.cancel_button):
                self.assertTrue(widget.winfo_ismapped())
                self.assertGreater(widget.winfo_width(),0)
                self.assertGreater(widget.winfo_height(),0)
                self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),splash.window.winfo_rooty()+splash.window.winfo_height())
            self.assertEqual(win.state(),"withdrawn")
            self.assertLessEqual(splash.studio.winfo_rootx()+splash.studio.winfo_width(),splash.mark.winfo_rootx())
            self.assertEqual(len(splash.photos),2)
            self.assertEqual(splash.run(lambda report:(report("Verificado",1,1),42)[1],"Comprobando perfil"),42)
            self.assertIsNone(splash.job)
            splash.close()
            self.assertEqual(win.state(),"withdrawn")
        finally:
            if splash is not None:splash.close()
            win.destroy()
            del splash,win
            gc.collect()
