"""Product-facing tests: browsing, schedule preview and direct six-tile editing."""
import gc
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from shiftme.core import PHASES,Schedule,Settings,load_settings
from shiftme.dashboard import schedule_segments,PRESETS
from shiftme.gallery_browser import matching_themes
from shiftme.library import Theme,create_theme,originals
from shiftme.art import scene

class VisualModels(unittest.TestCase):
    def test_full_day_segments_include_wrap_and_have_no_gaps(self):
        schedule=Schedule(("01:30","05:00","09:00","12:00","17:00","20:00"))
        spans=schedule_segments(schedule)
        self.assertEqual(spans[0],("night",0,90))
        self.assertEqual(spans[-1],("night",1200,1440))
        self.assertEqual(sum(end-start for _,start,end in spans),1440)
        self.assertTrue(all(a[2]==b[1] for a,b in zip(spans,spans[1:])))
        for times in PRESETS.values():
            self.assertEqual(len(Schedule(times).times),6)

    def test_starters_have_six_distinct_originals_and_no_profile_writes(self):
        from shiftme.starter_collections import artwork,TEMPLATES,starter_draft
        from shiftme.library import normalize
        from hashlib import sha256
        for template in TEMPLATES:
            values=[artwork(template,phase,(160,90)) for phase in PHASES]
            self.assertEqual(len({sha256(v).digest() for v in values}),6)
            self.assertTrue(all(normalize(v).startswith(b"BM") for v in values))
        self.assertEqual(len({artwork(t,"dawn",(160,90)) for t in TEMPLATES}),len(TEMPLATES))

    def test_search_and_historical_filter(self):
        themes=(Theme("horizon","Horizon"),Theme("a"*32,"Bosque Azul"),Theme("b"*32,"Bosque histórico",4))
        self.assertEqual([t.id for t in matching_themes(themes,"bosque","Completas")],["a"*32])
        self.assertEqual([t.id for t in matching_themes(themes,"BOSQUE","Históricas")],["b"*32])
        self.assertEqual(matching_themes(themes,"nada","Todas"),())

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class VisualUI(unittest.TestCase):
    def test_presets_are_unsaved_and_timeline_selects_without_mutation(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import preview,close
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None; calls=[]
            try:
                app=App(win,root,adapter=calls.append,start_timer=False)
                preview(app)
                app.choose_preset("Nocturno")
                self.assertEqual(tuple(v.get() for v in app.timevars),PRESETS["Nocturno"])
                self.assertEqual(app.schedule_state.get(),"Sin guardar")
                self.assertEqual(load_settings(root),Settings())
                win.update()
                app.timeline.pick(SimpleNamespace(x=int(app.timeline.winfo_width()*.9)))
                self.assertFalse(app.follow_current)
                self.assertEqual(app.preview_phase.get(),"Tarde")
                app.timevars[2].set("invalid")
                self.assertFalse(app.timeline.valid)
                self.assertEqual(app.schedule_state.get(),"Horario inválido")
                self.assertEqual(calls,[])
            finally:
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_gallery_six_thumbnails_search_and_selection_no_activation(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import until,close
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None; calls=[]
            ident=create_theme(root,"Bosque Azul",{p:scene(p,32,18) for p in PHASES})
            try:
                app=App(win,root,adapter=calls.append,start_timer=False)
                app.browse_gallery()
                dialog=app.gallery_browser
                dialog.query.set("Bosque")
                until(win,lambda:not dialog.job.busy and dialog.pending is None)
                self.assertEqual(set(dialog.photos),set(PHASES))
                self.assertEqual(dialog.current().id,ident)
                dialog.query.set("no matches")
                self.assertEqual(str(dialog.use["state"]),"disabled")
                dialog.query.set("Bosque")
                until(win,lambda:not dialog.job.busy and dialog.pending is None)
                dialog.choose()
                self.assertEqual(app.selected_theme(),ident)
                self.assertEqual(load_settings(root),Settings())
                self.assertEqual(calls,[])
                self.assertIsNone(app.gallery_browser)
            finally:
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_tile_swap_remove_and_undo_keep_exact_originals(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import close
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            images={p:scene(p,32,18) for p in PHASES}
            try:
                app=App(win,root,adapter=lambda _:self.fail("No wallpaper mutation"),start_timer=False)
                app.import_custom()
                editor=app.theme_editor
                editor.name.set("Six")
                for phase,data in images.items():
                    editor.draft.replace(phase,data,phase)
                    editor.paint(phase)
                editor.changed()
                # Native minimum geometry includes fixed chrome. The action
                # must be visible at both minimum and preferred dimensions.
                for width,height in (editor.window.minsize(),(810,640)):
                    editor.window.geometry(f"{width}x{height}")
                    win.update()
                    widgets=[editor.save_button,editor.batch_button,editor.template_button,*editor.labels.values()]
                    for widget in widgets:
                        self.assertTrue(widget.winfo_ismapped(),str(widget))
                        self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),
                                             editor.window.winfo_rooty()+editor.window.winfo_height())
                editor.select("dawn"); editor.begin_swap(); editor.select("night")
                self.assertEqual(editor.draft.images["night"].data,images["dawn"])
                editor.undo()
                self.assertEqual(editor.draft.images["night"].data,images["night"])
                editor.remove_selected()
                self.assertEqual(str(editor.save_button["state"]),"disabled")
                self.assertEqual(editor.progress["value"],5)
                editor.undo()
                self.assertEqual(str(editor.save_button["state"]),"normal")
                editor.save()
                self.assertEqual(originals(root,app.selected_theme())[1],images)
                self.assertEqual(load_settings(root),Settings())
            finally:
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_template_load_is_draft_only_and_saves_six_images(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import close
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            try:
                app=App(win,root,adapter=lambda _:self.fail("No wallpaper mutation"),start_timer=False)
                app.import_custom()
                editor=app.theme_editor
                editor.use_template("Costa")
                self.assertEqual(editor.name.get(),"Costa tranquila")
                self.assertEqual(set(editor.photos),set(PHASES))
                self.assertFalse((root/"themes").exists())
                self.assertFalse((root/"settings.json").exists())
                editor.save()
                name,images=originals(root,app.selected_theme())
                self.assertEqual(name,"Costa tranquila")
                self.assertEqual(set(images),set(PHASES))
                self.assertTrue(all(raw.startswith(b"\x89PNG") for raw in images.values()))
                self.assertEqual(load_settings(root),Settings())
            finally:
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()
