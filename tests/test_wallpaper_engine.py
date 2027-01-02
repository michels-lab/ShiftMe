"""Detached workers, cancellation boundary and latest-intent GUI regressions."""
import gc
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from threading import Event,get_ident
from time import monotonic,sleep
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.display import DisplayAdapter
from shiftme.library import create_theme,originals
from shiftme.runtime import RuntimeScheduler,TickPlan
from shiftme.wallpaper_engine import (JobSlot,MutationGate,OperationCancelled,
    PreviewRequest,ApplyRequest,apply_request,render_preview,builtin_bitmap)

def drain(slot):
    deadline=monotonic()+10
    while monotonic()<deadline:
        result=slot.poll()
        if result is not None:
            return result
        sleep(.01)
    raise AssertionError("Worker did not settle")

class EngineTests(unittest.TestCase):
    def test_cancel_before_commit_and_after_commit_are_distinct(self):
        gate=MutationGate()
        self.assertTrue(gate.cancel())
        with self.assertRaises(OperationCancelled): gate.begin()
        gate=MutationGate()
        gate.begin()
        self.assertFalse(gate.cancel())
        self.assertTrue(gate.started)
        gate.check()
        with self.assertRaises(OperationCancelled): gate.begin()

    def test_one_worker_no_queued_native_mutations(self):
        entered=Event(); release=Event(); slot=JobSlot(); writes=[]
        def operation(gate):
            entered.set()
            if not release.wait(5): raise RuntimeError("fixture timeout")
            gate.begin()
            writes.append("native")
        try:
            slot.submit(operation)
            self.assertTrue(entered.wait(5))
            with self.assertRaisesRegex(RuntimeError,"busy"): slot.submit(operation)
            self.assertTrue(slot.cancel())
        finally:
            release.set()
        result=drain(slot)
        self.assertTrue(result.cancelled)
        self.assertFalse(result.mutated)
        self.assertEqual(writes,[])
        self.assertFalse(slot.busy)

    def test_stale_auto_phase_and_changed_profile_never_reach_setter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            images={p:scene(p,32,18) for p in PHASES}
            ident=create_theme(root,"Six",images)
            settings=Settings(theme=ident,automatic=True)
            save_settings(root,settings)
            calls=[]
            display=DisplayAdapter(root,calls.append,lambda:(32,18))
            request=ApplyRequest(settings,"day",settings,automatic=True)
            gate=MutationGate()
            with self.assertRaises(OperationCancelled):
                apply_request(root,display,None,request,gate,wall=lambda:datetime(2026,12,10,12))
            self.assertFalse(gate.started)
            save_settings(root,replace(settings,automatic=False))
            with self.assertRaisesRegex(ValueError,"preferencias cambiaron"):
                apply_request(root,display,None,request,MutationGate(),wall=lambda:datetime(2026,12,10,10))
            self.assertEqual(calls,[])
            self.assertEqual(originals(root,ident)[1],images)

    def test_render_preview_is_pure_and_native_apply_is_verified_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"profile"
            preview=render_preview(root,PreviewRequest("horizon","night","fit",(128,96),130),MutationGate())
            self.assertTrue(preview.startswith(b"P6\n"))
            self.assertFalse(root.exists())
            calls=[]
            display=DisplayAdapter(root,calls.append,lambda:(128,96))
            gate=MutationGate()
            apply_request(root,display,None,ApplyRequest(Settings(),"night",Settings()),gate)
            self.assertTrue(gate.started)
            self.assertEqual(len(calls),1)
            self.assertEqual(calls[0].read_bytes(),builtin_bitmap("night"))
            self.assertFalse((root/"settings.json").exists())

    def test_native_boundary_is_after_render_preparation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); path=root/"source.bmp"
            path.write_bytes(scene("day",32,18)); calls=[]
            display=DisplayAdapter(root,calls.append,lambda:(64,48))
            def cancel():
                raise OperationCancelled()
            with self.assertRaises(OperationCancelled):
                display.apply(path,"fit",before_apply=cancel)
            self.assertEqual(calls,[])
            self.assertEqual(list((root/"generated"/"display").glob("*.bmp")),[])

    def test_cancelled_render_cannot_exhaust_cache_or_remove_previous_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); path=root/"source.bmp"
            path.write_bytes(scene("day",32,18)); calls=[]
            display=DisplayAdapter(root,calls.append,lambda:(64,48))
            display.apply(path,"fit",size=(64,48))
            previous=calls[-1]
            unknown=previous.parent/"unknown.txt"
            unknown.write_text("keep")
            def cancel(): raise OperationCancelled()
            for width in range(65,89):
                with self.assertRaises(OperationCancelled):
                    display.apply(path,"fit",size=(width,48),before_apply=cancel)
            self.assertEqual(list(previous.parent.glob("*.bmp")),[previous])
            self.assertTrue(unknown.is_file())
            self.assertEqual(calls,[previous])
            display.apply(path,"fit",size=(128,48))
            self.assertEqual(len(calls),2)

    def test_scheduler_only_records_confirmed_outcome(self):
        scheduler=RuntimeScheduler(steady=lambda:10)
        state=Settings(automatic=True); now=datetime(2026,12,10,10)
        plan=scheduler.plan(state,now)
        self.assertIsInstance(plan,TickPlan)
        self.assertIsNone(scheduler.last)
        scheduler.reset()
        self.assertEqual(scheduler.settle(plan).state,"stale")
        plan=scheduler.plan(state,now)
        self.assertEqual(scheduler.settle(plan,OSError("readback")).state,"retry")
        self.assertIsNone(scheduler.last)
        scheduler.reset()
        plan=scheduler.plan(state,now)
        self.assertEqual(scheduler.settle(plan).state,"applied")
        self.assertEqual(scheduler.plan(state,now).state,"unchanged")
        mode=replace(state,display_mode="fit")
        self.assertIsInstance(scheduler.plan(mode,now),TickPlan)

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class EngineUI(unittest.TestCase):
    def test_latest_preview_wins_while_slow_worker_does_not_block_ui(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import until,preview,close
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            entered=Event(); release=Event(); observed=[]
            def render(root,request,gate):
                observed.append((request.phase,get_ident()))
                if request.phase=="dawn":
                    entered.set()
                    if not release.wait(5): raise RuntimeError("Tk blocked")
                return render_preview(root,request,gate)
            try:
                app=App(win,root,adapter=lambda p:self.fail("No wallpaper mutation"),start_timer=False)
                # Independent of the wall-clock phase of the hosted runner.
                app.select_phase("noon")
                preview(app)
                self.assertEqual(app._preview_lifecycle.rendered.phase,"noon")
                ui=get_ident()
                with patch("shiftme.__main__.render_preview",side_effect=render):
                    app.select_phase("dawn")
                    until(win,entered.is_set)
                    app.select_phase("day")
                    app.select_phase("night")
                    self.assertEqual(app._preview_pending[1].phase,"night")
                    release.set()
                    preview(app)
                self.assertEqual([p for p,_ in observed],["dawn","night"])
                self.assertTrue(all(thread!=ui for _,thread in observed))
                self.assertTrue(app.preview.image)
                self.assertEqual(app.preview_phase.get(),"Noche")
            finally:
                release.set()
                if app is not None: close(app)
                else: win.destroy()
                del app,win
                gc.collect()

    def test_pause_cancels_preparation_and_close_waits_for_native_transaction(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from ui_wait import until,preview,wallpaper,close
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            entered=Event(); release=Event(); calls=[]; threads=[]
            def blocked_prepare(root,display,monitor,request,gate):
                entered.set()
                if not release.wait(5): raise RuntimeError("Tk blocked")
                return apply_request(root,display,monitor,request,gate)
            def native(path):
                calls.append(path)
                threads.append(get_ident())
                entered.set()
                if not release.wait(5): raise RuntimeError("Tk blocked")
            try:
                app=App(win,root,adapter=native,start_timer=False)
                preview(app)
                ui=get_ident()
                with patch("shiftme.__main__.apply_request",side_effect=blocked_prepare):
                    self.assertTrue(app.apply_preview_phase())
                    until(win,entered.is_set)
                    app.pause()
                    self.assertFalse(app.settings.automatic)
                    self.assertEqual(calls,[])
                    release.set()
                    wallpaper(app)
                self.assertEqual(calls,[])
                entered.clear(); release.clear()
                self.assertTrue(app.apply_preview_phase())
                until(win,entered.is_set)
                self.assertEqual(len(calls),1)
                self.assertNotEqual(threads[0],ui)
                self.assertFalse(app.apply_preview_phase())
                app.quit()
                self.assertFalse(app.closing)
                self.assertTrue(app._exit_pending)
                release.set()
                until(win,lambda:app.closing)
                self.assertEqual(len(calls),1)
                self.assertFalse(load_settings(root).automatic)
            finally:
                release.set()
                if app is not None and not app.closing: close(app)
                elif app is None: win.destroy()
                del app,win
                gc.collect()
