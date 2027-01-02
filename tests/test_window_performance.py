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

    @unittest.skipUnless(os.name=="nt","Native Windows minimize/restore")
    def test_native_minimize_retains_controls_geometry_and_image(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import close,until,preview
        from shiftme.wallpaper_engine import render_preview
        with tempfile.TemporaryDirectory() as temp:
            win=tk.Tk(); app=None
            renders=[]
            def render(root,request,gate):
                renders.append(request.phase)
                return render_preview(root,request,gate)
            try:
                with patch("shiftme.__main__.render_preview",side_effect=render):
                    app=App(win,Path(temp),adapter=lambda _:self.fail("Restore applied wallpaper"),
                            start_timer=False)
                    app.select_phase("noon")
                    preview(app)
                    before=app.photo
                    self.assertIsNotNone(before)
                    widgets=(app.product_header,app.about_button,app.hide_button,app.hero,
                             app.preview,*app.phase_buttons.values(),app.follow_button,
                             app.apply_preview_button,app.save_theme_button)
                    ids=[w.winfo_id() for w in widgets]
                    sizes=[(w.winfo_width(),w.winfo_height()) for w in widgets]
                    count=len(renders)
                    for _ in range(5):
                        win.iconify()
                        until(win,lambda:win.state()=="iconic" and not app._preview_lifecycle.visible)
                        win.deiconify()
                        until(win,lambda:app._preview_lifecycle.visible)
                        preview(app)
                        self.assertEqual([w.winfo_id() for w in widgets],ids)
                        self.assertEqual([(w.winfo_width(),w.winfo_height()) for w in widgets],sizes)
                        self.assertTrue(all(w.winfo_ismapped() for w in widgets))
                        self.assertIs(app.photo,before)
                    self.assertEqual(len(renders),count)
                    self.assertFalse((Path(temp)/"settings.json").exists())
            finally:
                if app is not None:close(app)
                else:win.destroy()
                del app,win
                gc.collect()

    def test_page_swap_preserves_parent_mapping_and_native_children(self):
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
                with patch.object(win,"event_generate",wraps=win.event_generate) as native:
                    app.show_page("schedule")
                    app.show_page("home")
                    app.show_page("schedule")
                    until(win,lambda:app.controls.winfo_ismapped() and not app.hero.winfo_ismapped())
                    win.update()
                    self.assertEqual(parent_events,[])
                    self.assertTrue(all(entry.winfo_ismapped() for _,entry in app.time_widgets))
                    native.assert_not_called()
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
            for widget in (splash.identity,splash.status,splash.cancel_button):
                self.assertTrue(widget.winfo_ismapped())
                self.assertGreater(widget.winfo_width(),0)
                self.assertGreater(widget.winfo_height(),0)
                self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),splash.window.winfo_rooty()+splash.window.winfo_height())
            self.assertEqual(win.state(),"withdrawn")
            left=splash.identity.bbox(splash.mark)
            right=splash.identity.bbox(splash.studio)
            self.assertLess(left[2],right[0])
            self.assertEqual(left[2]-left[0],right[2]-right[0])
            self.assertEqual(left[1],right[1])
            self.assertGreaterEqual(left[0],0)
            self.assertLessEqual(right[2],splash.identity.winfo_width())
            self.assertEqual(len(splash.photos),3)
            self.assertAlmostEqual(float(splash.window.attributes("-alpha")),1.0)
            splash.progress.set_value(40)
            self.assertEqual(splash.progress.value,40)
            self.assertAlmostEqual(splash.progress.coords(splash.progress.fill)[2],
                                   splash.progress.winfo_width()*.4)
            # A compact high-DPI splash must retain its cancel/progress row.
            old_scale=float(win.tk.call("tk","scaling"))
            try:
                win.tk.call("tk","scaling",2.0)
                splash.window.geometry("360x310")
                splash.stage.set("Cancelando al terminar la lectura actual…")
                win.update()
                for control in (splash.status,splash.progress,splash.cancel_button):
                    self.assertTrue(control.winfo_ismapped())
                    self.assertLessEqual(control.winfo_rooty()+control.winfo_height(),
                                         splash.window.winfo_rooty()+splash.window.winfo_height())
                self.assertLessEqual(int(splash.status.cget("wraplength")),splash.identity.winfo_width()-44)
                left=splash.identity.bbox(splash.mark)
                right=splash.identity.bbox(splash.studio)
                self.assertLess(left[2],right[0])
                self.assertEqual(left[2]-left[0],right[2]-right[0])
            finally:
                win.tk.call("tk","scaling",old_scale)
            self.assertEqual(splash.run(lambda report:(report("Verificado",1,1),42)[1],"Comprobando perfil"),42)
            self.assertIsNone(splash.job)
            splash.close()
            self.assertEqual(win.state(),"withdrawn")
        finally:
            if splash is not None:splash.close()
            win.destroy()
            del splash,win
            gc.collect()


    def test_startup_allocates_real_controls_and_frame_before_reveal(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.splash import StartupSplash
        from shiftme.wallpaper_engine import render_preview,MutationGate
        from ui_wait import close,until
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            win=tk.Tk(); splash=None; app=None
            try:
                splash=StartupSplash(win)
                app=App(win,root,adapter=lambda _:self.fail("Startup preview applied wallpaper"),
                        start_timer=False,startup_preparing=True,initial_backup="Fixture")
                request=app.prepare_startup_surface()
                self.assertFalse(app._runtime_started)
                self.assertFalse(app._preview_lifecycle.visible)
                if os.name=="nt":
                    from shiftme.dpi import native_presentation
                    state=native_presentation(win)
                    self.assertFalse(state["layered"])
                    self.assertAlmostEqual(float(win.attributes("-alpha")),1.0)
                    self.assertTrue(app._startup_cloaked,"Native Windows cloak unavailable")
                    self.assertTrue(state["cloaked"]&1)
                    self.assertFalse(native_presentation(splash.window)["cloaked"])
                else:
                    self.assertAlmostEqual(float(win.attributes("-alpha")),0.0)
                self.assertGreaterEqual(app.preview.winfo_width(),12)
                self.assertGreaterEqual(app.preview.winfo_height(),12)
                self.assertTrue(all(button.winfo_ismapped() for button in app.phase_buttons.values()))
                frame=splash.run(lambda _:render_preview(root,request,MutationGate()),"Preparando vista")
                app.reveal_startup_surface(request,frame)
                splash.close()
                self.assertAlmostEqual(float(win.attributes("-alpha")),1.0)
                if os.name=="nt":
                    state=native_presentation(win)
                    self.assertFalse(state["layered"])
                    self.assertEqual(state["cloaked"],0)
                self.assertIsNotNone(app.preview.image)
                self.assertEqual(app._preview_lifecycle.rendered.width,request.width)
                self.assertFalse(app._runtime_started)
                app.start_runtime()
                until(win,lambda:app._preview_lifecycle.visible)
                self.assertTrue(app._runtime_started)
                self.assertFalse((root/"settings.json").exists())
            finally:
                if splash is not None:splash.close()
                if app is not None:close(app)
                else:win.destroy()
                del app,splash,win
                gc.collect()

    def test_selected_collection_prepares_other_phases_on_idle_lane(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.art import scene
        from shiftme.core import PHASES,Settings,save_settings
        from shiftme.library import create_theme
        from shiftme.thumbnail_cache import preview_source
        from ui_wait import close,until
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Six",{p:scene(p,64,36) for p in PHASES})
            save_settings(root,Settings(theme=ident))
            before=(root/"settings.json").read_bytes()
            win=tk.Tk(); app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("Warmup applied wallpaper"),
                        start_timer=False,initial_backup="Fixture")
                until(win,lambda:app._warm_key is not None and not app._warm_remaining
                      and app._warm_context is None and not app._preview_job.busy
                      and app._preview_after is None,timeout=25)
                theme,side,_=app._warm_key
                self.assertEqual(theme,ident)
                with patch("shiftme.thumbnail_cache.verified_file_preview_ppm",side_effect=AssertionError("cold read after warmup")):
                    for phase in PHASES:
                        preview_source(root,ident,phase,side=side)
                # Re-selecting the current phase must reuse the displayed
                # frame; switching phases must preserve the warmed revision.
                from shiftme.core import PHASE_LABELS
                from ui_wait import preview
                current=next(p for p in PHASES if PHASE_LABELS[p]==app.preview_phase.get())
                photo=app.photo
                revision=app._preview_lifecycle.revision
                app.select_phase(current)
                self.assertIs(app.photo,photo)
                self.assertFalse(app._preview_job.busy)
                other=next(p for p in PHASES if p!=current)
                app.select_phase(other)
                preview(app)
                self.assertEqual(app._preview_lifecycle.revision,revision)
                self.assertEqual(app._warm_key[2],revision)
                self.assertEqual(app._warm_remaining,[])
                self.assertEqual((root/"settings.json").read_bytes(),before)
                del photo
                win.withdraw()
                until(win,lambda:not app._preview_lifecycle.visible)
                self.assertFalse(app._preview_job.busy)
            finally:
                if app is not None:close(app)
                else:win.destroy()
                del app,win
                gc.collect()
