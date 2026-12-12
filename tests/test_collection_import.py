"""A pack is not a settings restore: byte preservation and explicit preview."""
import gc
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from shiftme.art import scene
from shiftme.collection_import import inspect_collection, add_collection, inspect_collections, add_collections
from shiftme.core import PHASES, LEGACY_PHASES, Schedule, Settings, save_settings, load_settings
from shiftme.library import create_theme, originals, theme_dir
from shiftme.recovery import export_selected, export_collection, verify_bundle


class CollectionImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "target"
        self.source = self.base / "source"
        self.images = {p: scene(p, 32, 18) for p in PHASES}
        self.path = self.base / "world.shiftme"
        source_id = create_theme(self.source, "Living World", self.images)
        source_settings = Settings(theme=source_id, automatic=True)
        save_settings(self.source, source_settings)
        export_selected(self.source, source_settings, self.path)
        active = create_theme(self.root, "Current", self.images)
        self.current = Settings(Schedule(("00:30","05:00","08:00","12:30","18:00","21:00")),
                                active, True, "fill")
        save_settings(self.root, Settings(theme=active))
        save_settings(self.root, self.current)

    def preferences(self):
        return {p.name:p.read_bytes() for p in self.root.glob("settings*.json")}

    def test_read_only_preview_and_library_only_import(self):
        before = self.preferences()
        ids = set((self.root / "themes").iterdir())
        preview = inspect_collection(self.path)
        self.assertEqual(preview.name, "Living World")
        self.assertEqual(tuple(f.phase for f in preview.phases), PHASES)
        self.assertTrue(all(f.thumbnail.startswith(b"P6") and f.dimensions==(32,18) for f in preview.phases))
        self.assertEqual(preview.original_bytes, sum(map(len, self.images.values())))
        self.assertEqual(set((self.root / "themes").iterdir()), ids)
        result = add_collection(self.root, self.path, self.current, expected_digest=preview.archive_sha256)
        self.assertTrue(result.added)
        self.assertEqual(originals(self.root, result.ident), ("Living World", self.images))
        self.assertEqual(load_settings(self.root), self.current)
        self.assertEqual(self.preferences(), before)
        self.assertEqual(originals(self.root, self.current.theme), ("Current", self.images))
        self.assertEqual(len(set((self.root / "themes").iterdir()) - ids), 1)
        reused = add_collection(self.root, self.path, self.current, expected_digest=preview.archive_sha256)
        self.assertFalse(reused.added)
        self.assertEqual(reused.ident, result.ident)
        self.assertEqual(self.preferences(), before)

    def test_changed_archive_or_preferences_rejected_before_write(self):
        preview = inspect_collection(self.path)
        before = self.preferences()
        ids = set((self.root / "themes").iterdir())
        with self.assertRaises(ValueError):
            add_collection(self.root, self.path, Settings(), expected_digest=preview.archive_sha256)
        with self.path.open("ab") as file:
            file.write(b"changed after confirmation")
        with self.assertRaises(ValueError):
            add_collection(self.root, self.path, self.current, expected_digest=preview.archive_sha256)
        self.assertEqual(self.preferences(), before)
        self.assertEqual(set((self.root / "themes").iterdir()), ids)

    def test_damaged_matching_collection_preserved_not_reused(self):
        preview = inspect_collection(self.path)
        damaged = create_theme(self.root, preview.name, self.images)
        bmp = theme_dir(self.root, damaged) / "night.bmp"
        bmp.write_bytes(b"damaged bytes")
        before = self.preferences()
        result = add_collection(self.root, self.path, self.current, expected_digest=preview.archive_sha256)
        self.assertTrue(result.added)
        self.assertNotEqual(result.ident, damaged)
        self.assertEqual(bmp.read_bytes(), b"damaged bytes")
        self.assertEqual(self.preferences(), before)

    def test_historical_and_horizon_not_new_packs(self):
        historical = create_theme(self.source, "Old", {p:self.images[p] for p in LEGACY_PHASES}, historical=True)
        state = Settings(theme=historical)
        save_settings(self.source, state)
        path = self.base / "old.shiftme"
        export_selected(self.source, state, path)
        with self.assertRaisesRegex(ValueError, "seis"):
            inspect_collection(path)
        save_settings(self.source, Settings())
        path = self.base / "horizon.shiftme"
        export_selected(self.source, Settings(), path)
        with self.assertRaisesRegex(ValueError, "seis"):
            inspect_collection(path)

    def test_share_nonactive_pack_uses_neutral_defaults_and_exact_originals(self):
        preview = inspect_collection(self.path)
        added = add_collection(self.root, self.path, self.current, expected_digest=preview.archive_sha256)
        before = self.preferences()
        dest = self.base / "shared.shiftme"
        export_collection(self.root, added.ident, self.current, dest)
        settings, name, data = verify_bundle(dest)
        self.assertEqual(settings, Settings(theme=added.ident))
        self.assertEqual(name, preview.name)
        self.assertEqual(data, self.images)
        self.assertEqual(self.preferences(), before)
        old = dest.read_bytes()
        with self.assertRaises(FileExistsError):
            export_collection(self.root, added.ident, self.current, dest)
        self.assertEqual(dest.read_bytes(), old)
        with self.assertRaises(ValueError):
            export_collection(self.root, "horizon", self.current, self.base / "horizon.shiftme")
        with self.assertRaises(ValueError):
            export_collection(self.root, added.ident, Settings(), self.base / "stale.shiftme")
        legacy = create_theme(self.root, "Old", {p:self.images[p] for p in LEGACY_PHASES}, historical=True)
        with self.assertRaisesRegex(ValueError, "seis"):
            export_collection(self.root, legacy, self.current, self.base / "legacy.shiftme")
        self.assertFalse((self.base / "legacy.shiftme").exists())
        self.assertEqual(self.preferences(), before)

    def second_pack(self):
        ident = create_theme(self.source, "Another World", self.images)
        state = Settings(theme=ident)
        save_settings(self.source, state)
        path = self.base/"another.shiftme"
        export_selected(self.source,state,path)
        return path

    def test_batch_preview_commit_dedupe_and_preferences(self):
        second = self.second_pack()
        before = self.preferences()
        paths = (self.path,second,self.path)
        previews = inspect_collections(paths)
        requests = tuple((p,v.archive_sha256) for p,v in zip(paths,previews))
        result = add_collections(self.root, requests, self.current)
        self.assertEqual([r.added for r in result],[True,True,False])
        self.assertEqual(result[0].ident,result[2].ident)
        self.assertEqual(originals(self.root,result[1].ident),("Another World",self.images))
        self.assertEqual(self.preferences(),before)
        again=add_collections(self.root,requests,self.current)
        self.assertFalse(any(r.added for r in again))
        self.assertEqual([r.ident for r in result],[r.ident for r in again])

    def test_batch_changed_last_archive_publishes_nothing(self):
        second=self.second_pack()
        paths=(self.path,second)
        previews=inspect_collections(paths)
        before=self.preferences()
        ids=set((self.root/"themes").iterdir())
        with second.open("ab") as handle:
            handle.write(b"changed")
        with self.assertRaises(ValueError):
            add_collections(self.root,tuple((p,v.archive_sha256) for p,v in zip(paths,previews)),self.current)
        self.assertEqual(self.preferences(),before)
        self.assertEqual(set((self.root/"themes").iterdir()),ids)

    def test_batch_capacity_preflight_preserves_live_library(self):
        second=self.second_pack()
        paths=(self.path,second)
        previews=inspect_collections(paths)
        before=self.preferences()
        ids=set((self.root/"themes").iterdir())
        # Active plus two additions would exceed this test ceiling.
        with patch("shiftme.library.MAX_THEMES",2):
            with self.assertRaises(ValueError):
                add_collections(self.root,tuple((p,v.archive_sha256) for p,v in zip(paths,previews)),self.current)
        self.assertEqual(self.preferences(),before)
        self.assertEqual(set((self.root/"themes").iterdir()),ids)

    def test_empty_profile_remains_default_without_settings_file(self):
        root = self.base / "new"
        preview = inspect_collection(self.path)
        result = add_collection(root, self.path, Settings(), expected_digest=preview.archive_sha256)
        self.assertTrue(result.added)
        self.assertEqual(load_settings(root), Settings())
        self.assertFalse((root / "settings.json").exists())


@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1", "Requires Tk desktop")
class CollectionImportUI(unittest.TestCase):
    def test_native_review_confirm_cancel_and_app_import_preserve_active_state(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from shiftme.collection_review import CollectionReview
        from ui_wait import close
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); source=base/"source"; root=base/"target"
            images={p:scene(p,32,18) for p in PHASES}
            ident=create_theme(source,"Living World",images)
            src=Settings(theme=ident)
            save_settings(source,src)
            archive=base/"world.shiftme"; export_selected(source,src,archive)
            active=create_theme(root,"Current",images)
            settings=Settings(theme=active,automatic=True)
            save_settings(root,settings)
            before=(root/"settings.json").read_bytes()
            window=tk.Tk(); app=None; calls=[]
            try:
                app=App(window,root,adapter=calls.append,start_timer=False)
                review=CollectionReview(window,inspect_collection(archive))
                window.update()
                self.assertEqual(len(review.photos),6)
                self.assertTrue(review.confirm_button.winfo_ismapped())
                review.close()
                self.assertFalse(review.result)
                review=CollectionReview(window,inspect_collection(archive))
                review.confirm()
                self.assertTrue(review.result)
                preview=inspect_collection(archive)
                review=CollectionReview(window,preview,additional=(preview,))
                review.selector.current(1)
                review.show_preview(1)
                window.update()
                self.assertEqual(len(review.photos),6)
                self.assertTrue(review.confirm_button.winfo_ismapped())
                review.close()
                self.assertFalse(review.result)
                with patch("shiftme.__main__.filedialog.askopenfilenames",return_value=(str(archive),)), \
                     patch("shiftme.__main__.ask_collections",return_value=False):
                    app.add_portable_collection()
                self.assertEqual(len(list((root/"themes").iterdir())),1)
                with patch("shiftme.__main__.filedialog.askopenfilenames",return_value=(str(archive),)), \
                     patch("shiftme.__main__.ask_collections",return_value=True):
                    app.add_portable_collection()
                self.assertEqual(len(list((root/"themes").iterdir())),2)
                self.assertEqual(app.settings,settings)
                self.assertEqual(app.selected_theme(),active)
                self.assertEqual((root/"settings.json").read_bytes(),before)
                self.assertEqual(calls,[])
                shared=base/"shared.shiftme"
                app.theme_var.set(next(k for k,v in app.choices.items() if v!=active and v!="horizon"))
                with patch("shiftme.__main__.filedialog.asksaveasfilename",return_value=str(shared)):
                    app.share_collection()
                packed,name,data=verify_bundle(shared)
                self.assertEqual(name,"Living World")
                self.assertEqual(data,images)
                self.assertFalse(packed.automatic)
                self.assertEqual(app.settings,settings)
                self.assertEqual((root/"settings.json").read_bytes(),before)
                self.assertEqual(calls,[])
            finally:
                if app is not None: close(app)
                else: window.destroy()
                del app,window
                gc.collect()


if __name__=="__main__":
    unittest.main()
