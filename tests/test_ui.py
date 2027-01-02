from datetime import datetime
from ui_wait import preview as wait_preview, wallpaper as wait_wallpaper, close as close_app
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
                wait_preview(app); win.update()
                self.assertGreater(app.preview.winfo_width(),100)
                self.assertTrue(app.preview.image)
                self.assertEqual(calls,[])
                app.preview_phase.set("Noche")
                app.show_preview()
                win.update()
                app.enabled.set(True)
                self.assertTrue(app.save())
                self.assertTrue(load_settings(tmp).automatic)
                app.apply(); wait_wallpaper(app)
                self.assertEqual(len(calls),1)
                self.assertTrue(calls[0].is_file())
                from shiftme.library import create_theme
                from shiftme.art import scene
                from shiftme.core import PHASES
                ident=create_theme(tmp,"Test gallery",{p:scene(p,32,18) for p in PHASES})
                app.refresh_gallery(ident)
                from shiftme.core import PHASE_LABELS
                for phase in PHASES:
                    app.select_phase(phase)
                    wait_preview(app); win.update()
                    self.assertEqual(app.preview_phase.get(),PHASE_LABELS[phase])
                    self.assertEqual(app.selected_theme(),ident)
                    self.assertTrue(app.preview.image)
                self.assertEqual(len(app.timevars),6)
                self.assertTrue(app.save())
                app.display.size=lambda:(128,96)
                app.display_var.set("Rellenar")
                app.show_preview()
                self.assertTrue(app.save())
                self.assertEqual(load_settings(tmp).display_mode,"fill")
                app.apply(); wait_wallpaper(app)
                self.assertEqual(calls[-1].parent.name,"display")
                app.pause()
                self.assertFalse(load_settings(tmp).automatic)
                self.assertIn("Pausado",app.live.get())
                self.assertEqual(load_settings(tmp).theme,ident)
                self.assertEqual(len(calls),2)
            finally:
                close_app(app)
                del app,win
                gc.collect()

    def test_visual_editor_cancel_and_duplicate_preserve_active(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.theme_draft import ThemeDraft
        from shiftme.art import scene
        from shiftme.core import PHASES,Settings,load_settings
        from shiftme.library import library_health,originals
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("Editor must not change wallpaper"),start_timer=False)
                app.import_custom()
                dialog=app.theme_editor
                self.assertEqual(str(dialog.save_button["state"]),"disabled")
                dialog.name.set("Draft")
                for p in PHASES:
                    dialog.draft.replace(p,scene(p,32,18),p)
                    dialog.paint(p)
                dialog.changed()
                win.update()
                self.assertEqual(str(dialog.save_button["state"]),"normal")
                self.assertEqual(len(dialog.photos),6)
                self.assertEqual(set(dialog.labels),set(PHASES))
                for phase in PHASES:
                    widget=dialog.labels[phase]
                    self.assertTrue(widget.winfo_ismapped())
                    self.assertTrue(widget.cget("image"))
                    self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(),dialog.window.winfo_rootx()+dialog.window.winfo_width())
                    self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),dialog.window.winfo_rooty()+dialog.window.winfo_height())
                self.assertTrue(dialog.save_button.winfo_ismapped())
                dialog.close()
                self.assertIsNone(app.theme_editor)
                self.assertEqual(len(library_health(root)[0]),1)
                app.import_custom()
                dialog=app.theme_editor
                dialog.name.set("Collection")
                for p in PHASES:
                    dialog.draft.replace(p,scene(p,32,18),p)
                    dialog.paint(p)
                dialog.changed(); dialog.save()
                ident=app.selected_theme()
                self.assertNotEqual(ident,"horizon")
                self.assertEqual(load_settings(root),Settings())
                app.duplicate_theme()
                dialog=app.theme_editor
                self.assertEqual(len(dialog.photos),6)
                dialog.name.set("Copy")
                dialog.save()
                copy=app.selected_theme()
                self.assertNotEqual(copy,ident)
                self.assertEqual(originals(root,copy)[1],originals(root,ident)[1])
                self.assertEqual(load_settings(root),Settings())
                self.assertEqual(len(library_health(root)[0]),3)
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_historical_collection_cannot_activate_until_six_real_images(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.art import scene
        from shiftme.core import PHASES,LEGACY_PHASES,Settings,load_settings
        from shiftme.library import create_theme,originals
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            calls=[]
            try:
                old={p:scene(p,32,18) for p in LEGACY_PHASES}
                ident=create_theme(root,"Historical",old,historical=True)
                app=App(win,root,adapter=calls.append,start_timer=False)
                app.refresh_gallery(ident)
                self.assertIn("4/6",app.theme_var.get())
                app.select_phase("noon")
                wait_preview(app)
                self.assertFalse(app.preview.image)
                with self.assertRaisesRegex(ValueError,"4/6"):
                    app.commit(Settings(theme=ident,automatic=True))
                self.assertEqual(load_settings(root),Settings())
                self.assertEqual(calls,[])
                app.duplicate_theme()
                dialog=app.theme_editor
                self.assertEqual(len(dialog.photos),4)
                self.assertEqual(str(dialog.save_button["state"]),"disabled")
                for phase in ("midnight","noon"):
                    dialog.draft.replace(phase,scene(phase,32,18),phase)
                    dialog.paint(phase)
                dialog.changed()
                self.assertEqual(str(dialog.save_button["state"]),"normal")
                dialog.name.set("Completed six")
                dialog.save()
                complete=app.selected_theme()
                self.assertNotEqual(complete,ident)
                self.assertEqual(set(originals(root,complete)[1]),set(PHASES))
                self.assertEqual(originals(root,ident)[1],old)
                app.commit(Settings(theme=complete,automatic=True))
                self.assertTrue(app._submit_wallpaper(app.settings,app.settings.schedule.phase(datetime.now()),"manual"))
                wait_wallpaper(app)
                self.assertEqual(len(calls),1)
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_compact_home_keeps_recovery_and_status_visible(self):
        import time
        import tkinter as tk
        from shiftme.__main__ import App
        with tempfile.TemporaryDirectory() as tmp:
            win=tk.Tk(); app=None
            try:
                app=App(win,Path(tmp),adapter=lambda _:None,start_timer=False)
                for geometry in ("680x720","820x760"):
                    win.geometry(geometry)
                    win.update()
                    wait_preview(app)
                    for widget in (app.gallery,app.preview,app.page_buttons["library"],app.backup_label,app.status_label):
                        self.assertTrue(widget.winfo_ismapped(),str(widget))
                        self.assertGreater(widget.winfo_height(),1)
                        self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),win.winfo_rooty()+win.winfo_height())
                        self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(),win.winfo_rootx()+win.winfo_width())
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_number_row_shortcuts_navigate_across_control_keysyms(self):
        import tkinter as tk
        from types import SimpleNamespace
        from shiftme.__main__ import App
        with tempfile.TemporaryDirectory() as tmp:
            win=tk.Tk(); app=None
            try:
                app=App(win,Path(tmp),adapter=lambda _:None,start_timer=False)
                cases=(("1",0,"home"),("exclam",0,"home"),("@",0,"schedule"),
                       ("2",0,"schedule"),("at",0,"schedule"),("#",0,"library"),
                       ("3",0,"library"),("numbersign",0,"library"),
                       ("@",50,"schedule"),("#",51,"library"),
                       ("",50,"schedule"),("",51,"library"))
                for keysym,keycode,page in cases:
                    event=SimpleNamespace(keysym=keysym,keycode=keycode)
                    self.assertEqual(app.navigate_shortcut(event),"break")
                    self.assertEqual(app.page,page)
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win

    def test_library_navigation_preserves_staged_schedule_and_selection(self):
        import tkinter as tk
        from shiftme.__main__ import App
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("Navigation applied a wallpaper"),start_timer=False)
                for geometry in ("680x720","840x740"):
                    win.geometry(geometry); win.update(); wait_preview(app)
                    app.timevars[1].set("invalid")
                    self.assertEqual(app.edit_state.get(),"Revisa horario")
                    app.timevars[1].set("06:25")
                    self.assertEqual(app.edit_state.get(),"Sin guardar")
                    app.select_phase("dawn")
                    before=app.settings
                    app.page_buttons["library"].invoke(); win.update()
                    self.assertEqual(app.page,"library")
                    self.assertTrue(app.page_buttons["library"].instate(["selected"]))
                    self.assertFalse(app.preview.winfo_ismapped())
                    for button in app.library_actions.values():
                        self.assertTrue(button.winfo_ismapped(),button.cget("text"))
                        self.assertLessEqual(button.winfo_rootx()+button.winfo_width(),win.winfo_rootx()+win.winfo_width())
                        self.assertLessEqual(button.winfo_rooty()+button.winfo_height(),win.winfo_rooty()+win.winfo_height())
                    app.page_buttons["home"].invoke(); win.update(); wait_preview(app)
                    self.assertEqual(app.page,"home")
                    self.assertEqual(app.timevars[1].get(),"06:25")
                    self.assertTrue(app.phase_buttons["dawn"].instate(["selected"]))
                    self.assertEqual(app.settings,before)
                    self.assertFalse((root/"settings.json").exists())
                    self.assertGreaterEqual(app.preview.winfo_height(),240)
                    app.page_buttons["schedule"].invoke(); win.update()
                    self.assertFalse(app.preview.winfo_ismapped())
                    for widget in (*app.action_buttons,app.auto_button,app.startup_button,app.monitor_button,app.display_choice,*(e for _,e in app.time_widgets)):
                        self.assertTrue(widget.winfo_ismapped(),str(widget))
                        self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),win.winfo_rooty()+win.winfo_height())
                    self.assertEqual(app.timevars[1].get(),"06:25")
                    self.assertEqual(app.settings,before)
                    app.show_page("home"); win.update()
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_shared_visual_tokens_and_responsive_home(self):
        import tkinter as tk
        from tkinter import ttk
        from shiftme.__main__ import App
        from shiftme.visual_theme import ACCENT, HOVER, SURFACE
        with tempfile.TemporaryDirectory() as tmp:
            win=tk.Tk(); app=None
            try:
                app=App(win,Path(tmp),adapter=lambda _:None,start_timer=False)
                style=ttk.Style(win)
                self.assertEqual(style.lookup("TButton","background"),SURFACE)
                self.assertEqual(style.lookup("TButton","background",("active",)),HOVER)
                self.assertEqual(style.lookup("TButton","foreground",("active",)),ACCENT)
                self.assertEqual(style.layout("Card.TFrame")[0][0],"ShiftCard.border")
                self.assertEqual(style.layout("Nav.TButton")[0][0],"ShiftNav.border")
                self.assertEqual(style.layout("Accent.TButton")[0][0],"ShiftAccent.border")
                ids=None
                for geometry,wide in (("1000x740",True),("680x720",False),("840x740",True),("680x720",False)):
                    win.geometry(geometry); win.update(); wait_preview(app); win.update()
                    self.assertEqual(app._wide,wide)
                    # The user's status, About and phase controls are always
                    # visible, and the decoded preview fits its allocated well.
                    for widget in (app.preview,app.status_label,app.backup_label,app.about_button,*app.phase_buttons.values(),app.page_buttons["library"],app.gallery,app.apply_preview_button,app.save_theme_button):
                        self.assertTrue(widget.winfo_ismapped(),str(widget))
                        self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(),win.winfo_rootx()+win.winfo_width(),str(widget))
                        self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),win.winfo_rooty()+win.winfo_height(),str(widget))
                    self.assertLessEqual(app.photo.width(),app.preview.winfo_width())
                    self.assertLessEqual(app.photo.height(),app.preview.winfo_height())
                    # One native geometry owner, no stale inner frame width.
                    for widget in (app.preview,app.preview_heading,app.follow_button,app.apply_preview_button):
                        self.assertIs(widget.master,app.hero)
                        self.assertLessEqual(abs(widget.winfo_rootx()+widget.winfo_width()-
                                                 (app.preview.winfo_rootx()+app.preview.winfo_width())),3)
                    children=app.hero.winfo_children()
                    self.assertEqual(len(children),13)
                    self.assertEqual(set(app.hero._boxes),{str(w) for w in children})
                    self.assertTrue(all(w.winfo_manager()=="place" for w in children))
                    current_ids=[w.winfo_id() for w in children]
                    if ids is None:
                        ids=current_ids
                    else:
                        self.assertEqual(current_ids,ids)
                    self.assertIs(app.worlds_button.master,app.gallery.master)
                    self.assertLessEqual(abs(app.worlds_button.winfo_rootx()+app.worlds_button.winfo_width()-
                                             (app.preview.winfo_rootx()+app.preview.winfo_width())),3)

                app.select_phase("dawn")
                self.assertTrue(app.phase_buttons["dawn"].instate(["selected"]))
                self.assertFalse(app.follow_button.instate(["selected"]))
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_read_only_preview_modal_repaints_and_cancel_is_responsive(self):
        import tkinter as tk
        from threading import Event
        from shiftme.archive_preview import PreviewJob,PreviewCancelled,wait_preview
        win=tk.Tk()
        release=Event()
        events=[]
        job=None
        try:
            def operation(report):
                report("Validando imágenes",1,4)
                release.wait(5)
                report("Validando imágenes",2,4)
                return 7
            job=PreviewJob(operation)
            def observe():
                # Real Tk timer must run while the worker is blocked.
                events.append("gui-tick")
                dialogs=[w for w in win.winfo_children() if isinstance(w,tk.Toplevel)]
                if not dialogs:
                    win.after(30,observe)
                    return
                dialog=dialogs[0]
                if not dialog.winfo_viewable():
                    win.after(30,observe)
                    return
                events.append("visible")
                def descendants(widget):
                    for child in widget.winfo_children():
                        yield child
                        yield from descendants(child)
                for widget in descendants(dialog):
                    if widget.winfo_class()=="TButton" and widget.cget("text")=="Cancelar":
                        widget.invoke()
                        events.append("cancel-click")
                        break
                release.set()
            win.after(150,observe)
            with self.assertRaises(PreviewCancelled):
                wait_preview(win,job)
            self.assertIn("gui-tick",events)
            self.assertIn("visible",events)
            self.assertIn("cancel-click",events)
            self.assertFalse(any(isinstance(w,tk.Toplevel) for w in win.winfo_children()))
        finally:
            release.set()
            if job is not None:
                job.cancel()
            win.destroy()
            gc.collect()

    def test_archive_scope_pause_immediate_then_persist_and_reject_resume(self):
        import tkinter as tk
        from threading import Event
        from shiftme.__main__ import App
        from shiftme.core import Settings,save_settings,load_settings
        from shiftme.locking import exclusive
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            release=Event()
            try:
                save_settings(root,Settings(automatic=True))
                app=App(win,root,adapter=lambda _:self.fail("No wallpaper expected"),start_timer=False)
                entered=Event()
                observed=[]
                def work(report):
                    with exclusive(root/"settings.lock"):
                        entered.set()
                        if not release.wait(5):
                            raise RuntimeError("UI timer never released writer")
                        report("Commit",1,1)
                    return "complete"
                def request_pause():
                    if not entered.is_set():
                        win.after(20,request_pause)
                        return
                    try:
                        app.pause()
                        observed.append((app.settings.automatic,load_settings(root).automatic))
                        app.resume()
                        observed.append(app.settings.automatic)
                    finally:
                        release.set()
                with app.archive_scope() as active:
                    self.assertTrue(active)
                    win.after(100,request_pause)
                    self.assertEqual(app.run_archive_job(work,heading="Synthetic confirmed operation"),"complete")
                self.assertEqual(observed,[(False,True),False])
                self.assertFalse(load_settings(root).automatic)
                self.assertFalse(app._archive_active)
            finally:
                release.set()
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_confirmed_worker_exit_waits_and_does_not_cancel_publication(self):
        import tkinter as tk
        from threading import Event
        from shiftme.__main__ import App
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            release=Event()
            try:
                app=App(win,root,adapter=lambda _:None,start_timer=False)
                entered=Event()
                def work(report):
                    entered.set()
                    if not release.wait(5):
                        raise RuntimeError("UI timer did not run")
                    (root/"synthetic-published").write_bytes(b"complete")
                    report("Published",1,1)
                observed=[]
                def request_quit():
                    if not entered.is_set():
                        win.after(20,request_quit)
                        return
                    try:
                        app.quit()
                        observed.append((app.closing,app._archive_job.cancelling))
                    finally:
                        release.set()
                with app.archive_scope() as active:
                    self.assertTrue(active)
                    win.after(100,request_quit)
                    app.run_archive_job(work,heading="Synthetic confirmed write")
                    self.assertFalse(app.closing)
                self.assertEqual(observed,[(False,False)])
                self.assertEqual((root/"synthetic-published").read_bytes(),b"complete")
                # The deferred close is queued, not executed inside a writer callback.
                self.assertFalse(app.closing)
                close_app(app)
                self.assertTrue(app.closing)
            finally:
                release.set()
                if app is not None and not app.closing: close_app(app)
                elif app is None: win.destroy()
                del app,win
                gc.collect()

    def test_withdrawn_tray_archive_worker_does_not_map_or_wait_for_modal(self):
        import tkinter as tk
        from threading import Event
        from shiftme.archive_preview import PreviewJob,wait_preview
        win=tk.Tk()
        win.withdraw()
        release=Event()
        observations=[]
        try:
            def work(report):
                report("Guardando",0,1)
                if not release.wait(5):
                    raise RuntimeError("Hidden window timer did not run")
                report("Guardando",1,1)
                return "complete"
            job=PreviewJob(work,cancellable=False)
            def release_writer():
                observations.append((win.state(),len(win.winfo_children())))
                release.set()
            win.after(250,release_writer)
            self.assertEqual(wait_preview(win,job,on_progress=lambda *v:observations.append(v[:3])),"complete")
            self.assertIn(("withdrawn",0),observations)
            self.assertTrue(any(x==("Guardando",0,1) for x in observations))
            self.assertEqual(win.state(),"withdrawn")
        finally:
            release.set()
            win.destroy()
            gc.collect()

    def test_real_selected_and_full_archive_ui_roundtrip(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from shiftme.core import PHASES,Settings,save_settings,load_settings
        from shiftme.art import scene
        from shiftme.library import create_theme,originals,library_health
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); root=base/"profile"; win=tk.Tk(); app=None
            try:
                images={p:scene(p,16,16) for p in PHASES}
                ident=create_theme(root,"Original",images)
                save_settings(root,Settings(theme=ident,automatic=True))
                app=App(win,root,adapter=lambda _:self.fail("Archive must not change wallpaper"),start_timer=False)
                selected=base/"selected.shiftme"
                full=base/"full.shiftmelibrary"
                with patch("shiftme.__main__.messagebox.showerror",side_effect=AssertionError("Unexpected archive error")):
                    with patch("shiftme.__main__.filedialog.asksaveasfilename",return_value=str(selected)):
                        app.export()
                    with patch("shiftme.__main__.filedialog.asksaveasfilename",return_value=str(full)):
                        app.export_all()
                    self.assertTrue(selected.is_file() and full.is_file())
                    before={p:p.read_bytes() for p in root.rglob("*") if p.is_file()}
                    with patch("shiftme.__main__.filedialog.askopenfilename",return_value=str(full)), patch("shiftme.__main__.messagebox.askyesno",return_value=False):
                        app.import_all()
                    self.assertEqual({p:p.read_bytes() for p in root.rglob("*") if p.is_file()},before)
                    with patch("shiftme.__main__.filedialog.askopenfilename",return_value=str(selected)), patch("shiftme.__main__.messagebox.askyesno",return_value=True):
                        app.import_backup()
                    self.assertFalse(load_settings(root).automatic)
                    self.assertNotEqual(app.settings.theme,ident)
                    self.assertEqual(originals(root,app.settings.theme)[1],images)
                    with patch("shiftme.__main__.filedialog.askopenfilename",return_value=str(full)), patch("shiftme.__main__.messagebox.askyesno",return_value=True):
                        app.import_all()
                    self.assertFalse(load_settings(root).automatic)
                    self.assertEqual(originals(root,ident),("Original",images))
                    self.assertEqual(len(library_health(root)[0]),4)
                    self.assertIn("colecciones agregadas",app.status.get())
                    self.assertFalse(app._archive_active)
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_minimized_parent_routes_to_hidden_worker(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.archive_preview import PreviewJob,wait_preview
        win=tk.Tk()
        try:
            job=PreviewJob(lambda _:1,cancellable=False)
            with patch.object(win,"state",return_value="iconic"), patch("shiftme.archive_preview.wait_hidden",return_value=1) as hidden:
                self.assertEqual(wait_preview(win,job),1)
                hidden.assert_called_once_with(win,job,None)
        finally:
            win.destroy()
            gc.collect()

    def test_batch_editor_worker_cancel_and_reorder(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from shiftme.art import scene
        from shiftme.core import PHASES,Settings,load_settings
        from shiftme.library import originals
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"profile"; win=tk.Tk(); app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("Unexpected wallpaper change"),start_timer=False)
                app.import_custom(); dialog=app.theme_editor
                dialog.name.set("Batch fixture")
                paths={}
                for phase in PHASES:
                    p=Path(tmp)/(phase+".bmp"); p.write_bytes(scene(phase,32,18)); paths[phase]=p
                dialog.load_assignment(paths)
                win.update()
                self.assertEqual(set(dialog.photos),set(PHASES))
                self.assertTrue(dialog.batch_button.winfo_ismapped())
                self.assertTrue(dialog.reorder_button.winfo_ismapped())
                self.assertTrue(dialog.save_button.winfo_ismapped())
                self.assertFalse((root/"settings.json").exists())
                before=dict(dialog.draft.images)
                paths["night"].write_bytes(b"broken")
                dialog.load_assignment({"night":paths["night"]})
                self.assertEqual(dialog.draft.images,before)
                with patch("shiftme.theme_editor.Reorder") as picker:
                    picker.return_value.result=("swap","day","night")
                    dialog.reorder()
                self.assertEqual(dialog.draft.images["day"],before["night"])
                with patch("shiftme.theme_editor.Reorder") as picker:
                    picker.return_value.result=("clear","night",None)
                    dialog.reorder()
                self.assertNotIn("night",dialog.photos)
                self.assertEqual(str(dialog.save_button["state"]),"disabled")
                dialog.draft.apply_batch({"night":before["day"]})
                dialog.paint("night"); dialog.changed(); dialog.save()
                self.assertEqual(originals(root,app.selected_theme())[1]["day"],before["night"].data)
                self.assertEqual(load_settings(root),Settings())
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_verify_portable_backup_ui_does_not_import_or_pause(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from shiftme.art import scene
        from shiftme.core import PHASES,Settings,save_settings,load_settings
        from shiftme.library import create_theme
        from shiftme.full_backup import export_library
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"profile"; win=tk.Tk(); app=None
            try:
                ident=create_theme(root,"Fixture",{p:scene(p,32,18) for p in PHASES})
                state=Settings(theme=ident,automatic=True)
                save_settings(root,state)
                archive=Path(tmp)/"independent.shiftmelibrary"
                export_library(root,state,archive)
                app=App(win,root,adapter=lambda _:self.fail("Unexpected apply"),start_timer=False)
                win.update()
                app.show_page("library"); win.update()
                self.assertTrue(app.verify_backup_button.winfo_ismapped())
                with patch("shiftme.__main__.filedialog.askopenfilename",return_value=str(archive)), patch("shiftme.__main__.messagebox.showinfo") as info:
                    app.verify_portable_backup()
                    self.assertIn("Coincide con el perfil",info.call_args.args[1])
                from shiftme.collection_export import export_collection_lot
                lot=Path(tmp)/"exchange.zip"
                export_collection_lot(root,(ident,),state,lot)
                with patch("shiftme.__main__.filedialog.askopenfilename",return_value=str(lot)) as choose, patch("shiftme.__main__.messagebox.showinfo") as info:
                    app.verify_portable_backup()
                    self.assertIn("*.zip",choose.call_args.kwargs["filetypes"][0][1])
                    self.assertIn("1 de 1",info.call_args.args[1])
                    self.assertIn("Lote ZIP",info.call_args.args[1])
                self.assertEqual(load_settings(root),state)
                self.assertTrue(app.settings.automatic)
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_runtime_diagnostics_explicit_export_without_wallpaper_mutation(self):
        import tkinter as tk
        import json
        from unittest.mock import patch
        from shiftme.__main__ import App
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"profile"; win=tk.Tk(); app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("Diagnostic must not apply"),start_timer=False)
                win.geometry("680x720"); win.update()
                app.show_page("library"); win.update()
                self.assertTrue(app.diagnostics_button.winfo_ismapped())
                self.assertLessEqual(app.diagnostics_button.winfo_rootx()+app.diagnostics_button.winfo_width(),win.winfo_rootx()+win.winfo_width())
                out=Path(tmp)/"diagnostic.json"
                with patch("shiftme.__main__.messagebox.askyesno",return_value=False),patch("shiftme.__main__.filedialog.asksaveasfilename") as chooser:
                    app.runtime_diagnostics(); chooser.assert_not_called()
                with patch("shiftme.__main__.messagebox.askyesno",return_value=True),patch("shiftme.__main__.filedialog.asksaveasfilename",return_value=str(out)):
                    app.runtime_diagnostics()
                data=json.loads(out.read_text())
                self.assertEqual(data["events"][0]["event"],"session-start")
                self.assertFalse(data["current"]["automatic"])
                self.assertNotIn(str(root),out.read_text())
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()
