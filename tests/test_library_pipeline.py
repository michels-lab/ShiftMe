from ui_wait import close as close_app
"""Regression of collection read/write ownership, not elapsed-time assertions."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from threading import Event,get_ident
from shiftme.art import scene
from shiftme.core import PHASES,Settings,load_settings
from shiftme.library import (create_theme,theme_dir,preview_bitmap,manifest,
    gallery_snapshot,image_path,originals)
from shiftme.theme_draft import ThemeDraft

class CollectionPipeline(unittest.TestCase):
    def test_preview_reads_only_manifest_and_requested_bitmap(self):
        from shiftme import library
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); images={p:scene(p,32,18) for p in PHASES}
            ident=create_theme(root,"Six",images)
            with patch("shiftme.library.read_bounded",wraps=library.read_bounded) as read:
                self.assertEqual(preview_bitmap(root,ident,"night"),images["night"])
                self.assertEqual([Path(c.args[0]).name for c in read.call_args_list],
                                 ["manifest.json","night.bmp"])
            folder=theme_dir(root,ident)
            (folder/"day.original").write_bytes(b"damaged")
            # A valid preview is not a claim that the entire collection is valid.
            self.assertEqual(preview_bitmap(root,ident,"night"),images["night"])
            self.assertEqual(gallery_snapshot(root).damaged,(ident,))
            with self.assertRaises(ValueError):
                image_path(root,ident,"night",complete=True)
            (folder/"night.bmp").write_bytes(images["dawn"])
            with self.assertRaises(ValueError): preview_bitmap(root,ident,"night")
    def test_duplicate_snapshots_the_exact_verified_original_reads(self):
        from shiftme import library
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); images={p:scene(p,32,18) for p in PHASES}
            ident=create_theme(root,"Six",images)
            actual=library.read_bounded
            counts={}
            def read(path,*a,**kw):
                name=Path(path).name
                counts[name]=counts.get(name,0)+1
                if name=="night.original" and counts[name]>1:
                    return images["day"]
                return actual(path,*a,**kw)
            with patch("shiftme.library.read_bounded",side_effect=read):
                self.assertEqual(originals(root,ident),("Six",images))
            self.assertEqual(counts["night.original"],1)
            self.assertEqual(sum(counts.values()),13)
            marker=theme_dir(root,ident)/"manifest.json"
            marker.write_text(marker.read_text().replace('"schema": 2','"schema": 2, "schema": 2'),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Duplicate"):
                preview_bitmap(root,ident,"night")
            self.assertEqual(gallery_snapshot(root).damaged,(ident,))
    def test_immutable_draft_commit_and_interrupted_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); images={p:scene(p,32,18) for p in PHASES}
            draft=ThemeDraft.from_images("Original",images)
            frozen=draft.freeze()
            draft.name="Changed"
            draft.replace("night",images["dawn"],"changed")
            def fail(label,done,total):
                if done==3: raise OSError("interrupted fixture")
            with self.assertRaisesRegex(OSError,"interrupted"):
                frozen.commit(root,fail)
            self.assertEqual(list((root/"themes").iterdir()),[])
            ident=frozen.commit(root)
            self.assertEqual(originals(root,ident),("Original",images))
            self.assertEqual(load_settings(root),Settings())
    def test_snapshot_preserves_capacity_and_historical_contract(self):
        from shiftme.core import LEGACY_PHASES
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ident=create_theme(root,"Old",{p:scene(p,32,18) for p in LEGACY_PHASES},historical=True)
            snap=gallery_snapshot(root)
            self.assertEqual(snap.usage[0],1)
            self.assertEqual(snap.themes[-1].phase_count,4)
            self.assertEqual(snap.damaged,())
            self.assertTrue(preview_bitmap(root,ident,"night"))
            with self.assertRaisesRegex(ValueError,"4/6"):
                preview_bitmap(root,ident,"midnight")
            with self.assertRaisesRegex(ValueError,"4/6"):
                image_path(root,ident,"night",complete=True)

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires real Tk display")
class CollectionWorkerUI(unittest.TestCase):
    def test_save_uses_detached_worker_and_gui_remains_responsive(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.theme_draft import FrozenThemeDraft
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None
            entered=Event(); release=Event(); seen=[]; ui=get_ident()
            commit=FrozenThemeDraft.commit
            def controlled(frozen,root,progress=None):
                seen.append(get_ident())
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("Tk was blocked")
                return commit(frozen,root,progress)
            try:
                app=App(win,root,adapter=lambda p:self.fail("No wallpaper mutation"),start_timer=False)
                app.import_custom(); editor=app.theme_editor
                editor.name.set("Worker fixture")
                for phase in PHASES:
                    editor.draft.replace(phase,scene(phase,32,18),phase)
                editor.changed()
                def observe():
                    if not entered.is_set():
                        win.after(20,observe); return
                    editor.close()
                    seen.append((editor.closed,editor.saving))
                    release.set()
                win.after(100,observe)
                with patch.object(FrozenThemeDraft,"commit",controlled):
                    editor.save()
                self.assertNotEqual(seen[0],ui)
                self.assertEqual(seen[1],(False,True))
                self.assertIsNone(app.theme_editor)
                self.assertEqual(originals(root,app.selected_theme())[0],"Worker fixture")
                self.assertFalse((root/"settings.json").exists())
            finally:
                release.set()
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()
    def test_duplication_prepares_off_ui_thread_without_writes(self):
        import tkinter as tk
        from shiftme.__main__ import App
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); win=tk.Tk(); app=None; seen=[]
            ident=create_theme(root,"Existing",{p:scene(p,32,18) for p in PHASES})
            original=ThemeDraft.duplicate
            try:
                app=App(win,root,adapter=lambda p:self.fail("No wallpaper mutation"),start_timer=False)
                app.refresh_gallery(ident)
                def duplicate(root,ident,progress=None):
                    seen.append(get_ident())
                    return original(root,ident,progress)
                with patch.object(ThemeDraft,"duplicate",side_effect=duplicate):
                    app.duplicate_theme()
                self.assertNotEqual(seen,[get_ident()])
                self.assertEqual(set(app.theme_editor.draft.images),set(PHASES))
                app.theme_editor.close()
                self.assertEqual(gallery_snapshot(root).usage[0],1)
                self.assertEqual(load_settings(root),Settings())
            finally:
                if app is not None: close_app(app)
                else: win.destroy()
                del app,win
                gc.collect()
