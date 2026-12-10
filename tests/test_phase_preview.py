from ui_wait import preview as wait_preview, wallpaper as wait_wallpaper, close as close_app
"""Six-phase dashboard journey: next boundary, follow mode, and paused audition."""
import gc
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from shiftme.core import PHASES, PHASE_LABELS, Schedule, Settings, load_settings

class ScheduleTransitions(unittest.TestCase):
    def test_boundaries_and_midnight_wrap(self):
        s=Schedule()
        for i,start in enumerate(s.times):
            h,m=map(int,start.split(":"))
            now=datetime(2026,12,10,h,m)
            nxt=(i+1)%6
            phase,when,remaining=s.next_transition(now)
            self.assertEqual((phase,when),(PHASES[nxt],s.times[nxt]))
            self.assertGreater(remaining,0)
        self.assertEqual(s.next_transition(datetime(2026,12,10,23,59)),("midnight","00:00",1))
        custom=Schedule(("01:00","05:00","08:00","12:00","16:00","21:00"))
        self.assertEqual(custom.next_transition(datetime(2026,12,10,0,30)),("midnight","01:00",30))
        self.assertEqual(custom.next_transition(datetime(2026,12,10,23,30)),("midnight","01:00",90))

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class PreviewJourney(unittest.TestCase):
    def test_follow_manual_preview_and_no_profile_mutation(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.library import create_theme, originals
        from shiftme.art import scene
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None; calls=[]
            try:
                app=App(win,root,adapter=calls.append,start_timer=False)
                app.update_live(datetime(2026,12,10,8,59))
                self.assertEqual(app.preview_phase.get(),PHASE_LABELS["dawn"])
                self.assertIn("1m",app.live.get())
                app.update_live(datetime(2026,12,10,9))
                self.assertEqual(app.preview_phase.get(),PHASE_LABELS["day"])
                app.select_phase("night")
                app.update_live(datetime(2026,12,10,12))
                self.assertEqual(app.preview_phase.get(),PHASE_LABELS["night"])
                app.follow_button.invoke()
                self.assertTrue(app.follow_current)
                app.update_live(datetime(2026,12,10,12))
                self.assertEqual(app.preview_phase.get(),PHASE_LABELS["noon"])
                images={p:scene(p,32,18) for p in PHASES}
                ident=create_theme(root,"Audition",images)
                app.refresh_gallery(ident)
                app.select_phase("night")
                self.assertTrue(app.apply_preview_phase()); wait_wallpaper(app)
                self.assertEqual(calls[-1].read_bytes(),images["night"])
                self.assertEqual(calls[-1].parent.name,"verified")
                self.assertNotEqual(calls[-1],root/"themes"/ident/"night.bmp")
                self.assertEqual(load_settings(root),Settings())
                self.assertFalse((root/"settings.json").exists())
                self.assertEqual(originals(root,ident)[1],images)
                self.assertEqual(app.journal.events[-1]["phase"],"night")
                self.assertEqual(app.journal.events[-1]["event"],"preview-applied")
                app.resume()
                count=len(calls)
                self.assertFalse(app.apply_preview_phase())
                self.assertEqual(len(calls),count)
                self.assertTrue(load_settings(root).automatic)
                app.pause()
                self.assertFalse(load_settings(root).automatic)
                win.geometry("650x690")
                win.update()
                for widget in (app.follow_button,app.apply_preview_button):
                    self.assertTrue(widget.winfo_ismapped())
                    self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(),win.winfo_rootx()+win.winfo_width())
                self.assertTrue(app.apply_preview_phase()); wait_wallpaper(app)
                self.assertEqual(len(calls),count+1)
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()
    def test_partial_collection_and_adapter_error_do_not_claim_success(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.library import create_theme
        from shiftme.art import scene
        from shiftme.core import LEGACY_PHASES
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None; calls=[]
            def fail(path):
                calls.append(path)
                raise OSError("fixture")
            try:
                app=App(win,root,adapter=fail,start_timer=False)
                legacy=create_theme(root,"Historical",{p:scene(p,32,18) for p in LEGACY_PHASES},historical=True)
                app.refresh_gallery(legacy)
                app.select_phase("night")
                self.assertTrue(app.apply_preview_phase())
                wait_wallpaper(app)
                self.assertEqual(calls,[])
                app.refresh_gallery("horizon")
                app.select_phase("night")
                self.assertTrue(app.apply_preview_phase())
                wait_wallpaper(app)
                self.assertEqual(len(calls),1)
                self.assertEqual(app.journal.events[-1]["event"],"preview-failed")
                self.assertEqual(load_settings(root),Settings())
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()
