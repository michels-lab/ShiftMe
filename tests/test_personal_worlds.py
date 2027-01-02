"""Installed personal art appears directly in the gallery; profile writes are lazy."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import os

from shiftme.art import scene
from shiftme.collection_transport import add_selection
from shiftme.core import PHASES, Schedule, Settings, load_settings, save_settings
from shiftme.library import create_theme, originals, library_health
from shiftme.personal_worlds import STATUS, inspect_included, inspect_included_one, receipt, gallery_choices
from tools import living_worlds as art
from tools.personal_worlds_bundle import build, verify_packaged


class PersonalWorldsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        self.output = Path(self.tmp.name) / "payload"
        self.images = {phase: scene(phase, 36, 20) for phase in PHASES}
        folder = self.repo / "source"
        folder.mkdir()
        for phase, data in self.images.items():
            # The fixture art generator returns BMP; encode a distinct PNG for capture.
            from PIL import Image
            from io import BytesIO
            image = Image.open(BytesIO(data))
            image.save(folder / (phase + ".png"))
        self.images = {phase: (folder / (phase + ".png")).read_bytes() for phase in PHASES}
        path = art.capture(self.repo, "test-world", "personal-test", folder, "Synthetic test data")
        self.selection = self.repo / "artwork-source" / "personal-preview-selection.json"
        self.selection.write_bytes(art.json_bytes({"schema": 1, "status": STATUS,
            "worlds": [{"id": "test-world", "name": "Test World", "revision": "personal-test",
                        "manifest_sha256": art.sha_file(path / "manifest.json")}]}))

    def test_native_import_and_repeat_preserve_active_profile(self):
        self.assertEqual(build(self.repo, self.output), 1)
        selection = inspect_included(self.output)
        self.assertEqual(len(selection.previews), 1)
        self.assertEqual(selection.previews[0].name, "Test World")
        root = Path(self.tmp.name) / "profile"
        active = create_theme(root, "Current", self.images)
        initial = Settings(theme=active)
        save_settings(root, initial)
        current = Settings(Schedule(("00:15","05:30","08:30","12:30","17:30","21:30")),active,True,"fit")
        save_settings(root,current)
        before = {p.name: p.read_bytes() for p in root.glob("settings*.json")}
        first = add_selection(root, selection, current)
        self.assertEqual(len(first), 1)
        self.assertTrue(first[0].added)
        self.assertEqual(originals(root, first[0].ident), ("Test World", self.images))
        self.assertFalse(add_selection(root, selection, current)[0].added)
        self.assertEqual(load_settings(root), current)
        self.assertEqual({p.name: p.read_bytes() for p in root.glob("settings*.json")}, before)

    def test_installed_catalog_visible_before_profile_write_and_deduplicates(self):
        build(self.repo, self.output)
        root = Path(self.tmp.name) / "fresh-profile"
        rows = receipt(self.output)
        themes, _ = library_health(root)
        label = "Test World · Incluida"
        self.assertEqual(gallery_choices(root, themes, rows)[label], "included:test-world.shiftme")
        self.assertFalse(root.exists())
        selected = inspect_included_one("test-world.shiftme", self.output)
        with self.assertRaises(ValueError):
            inspect_included_one("../unknown.shiftme", self.output)
        wrong = dict(self.images)
        wrong["dawn"], wrong["noon"] = wrong["noon"], wrong["dawn"]
        custom = create_theme(root, "Test World", wrong)
        choices = gallery_choices(root, library_health(root)[0], rows)
        self.assertEqual(choices[label], "included:test-world.shiftme")
        self.assertIn(custom, choices.values())
        first = add_selection(root, selected, load_settings(root))[0]
        choices = gallery_choices(root, library_health(root)[0], rows)
        self.assertEqual(choices[label], first.ident)
        self.assertEqual(list(choices.values()).count(first.ident), 1)
        self.assertFalse(add_selection(root, selected, load_settings(root))[0].added)

    @unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE") == "1", "Requires real Tk display")
    def test_installed_world_is_selectable_without_file_picker(self):
        import tkinter as tk
        from unittest.mock import patch
        from shiftme.__main__ import App
        from ui_wait import preview as wait_preview, close as close_app
        build(self.repo, self.output)
        root = Path(self.tmp.name) / "ui-profile"
        root.mkdir()
        win = tk.Tk()
        app = None
        try:
            with patch("shiftme.__main__.included_root", return_value=self.output),                  patch("shiftme.personal_worlds.included_root", return_value=self.output),                  patch("shiftme.__main__.filedialog.askopenfilenames", side_effect=AssertionError("No manual import")):
                app = App(win, root, adapter=lambda _:None, start_timer=False)
                self.assertIn("Test World · Incluida", app.gallery.cget("values"))
                self.assertFalse((root / "themes").exists())
                before = load_settings(root)
                app.theme_var.set("Test World · Incluida")
                app.choose_gallery_theme()
                wait_preview(app)
                self.assertEqual(originals(root, app.selected_theme()), ("Test World", self.images))
                self.assertEqual(load_settings(root), before)
                self.assertEqual(app.theme_var.get(), "Test World · Incluida")
        finally:
            if app is not None: close_app(app)
            else: win.destroy()

    @unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE") == "1", "Requires real Tk display")
    def test_visual_browser_filters_reviews_and_only_writes_on_confirmation(self):
        import tkinter as tk
        import time
        from unittest.mock import patch
        from shiftme.__main__ import App
        from ui_wait import preview as wait_preview, close as close_app
        build(self.repo,self.output)
        root=Path(self.tmp.name)/"browser-profile"
        root.mkdir()
        win=tk.Tk();app=None
        def ready(browser):
            end=time.monotonic()+15
            while browser.ready is None and time.monotonic()<end:
                win.update(); time.sleep(.02)
            self.assertIsNotNone(browser.ready)
        try:
            with patch("shiftme.__main__.included_root",return_value=self.output),patch("shiftme.personal_worlds.included_root",return_value=self.output):
                app=App(win,root,adapter=lambda _:self.fail("Browsing changes wallpaper"),start_timer=False)
                before=load_settings(root)
                app.open_worlds();browser=app.world_browser
                app.open_worlds();self.assertIs(app.world_browser,browser)
                ready(browser)
                self.assertTrue(browser.window.winfo_viewable())
                self.assertIs(browser.window.focus_get(),browser.search)
                self.assertEqual(len(browser.photos),6)
                ready_filename=browser.ready
                photos=tuple(browser.photos)
                browser.query.set("WORLD TEST");win.update()
                self.assertEqual(browser.ready,ready_filename)
                self.assertEqual(tuple(browser.photos),photos)
                self.assertEqual(browser.results.cget("text"),"1 de 1 colecciones")
                browser.order.set("Nombre A–Z");browser.filter();win.update()
                self.assertEqual(browser.ready,ready_filename)
                self.assertEqual(tuple(browser.photos),photos)
                browser.query.set("no such world");win.update()
                self.assertEqual(browser.results.cget("text"),"0 de 1 colecciones")
                self.assertIsNone(browser.ready)
                self.assertEqual(str(browser.confirm_button["state"]),"disabled")
                browser.query.set("WORLD");ready(browser)
                self.assertFalse((root/"themes").exists())
                self.assertEqual(load_settings(root),before)
                browser.close();self.assertIsNone(app.world_browser)
                self.assertFalse((root/"themes").exists())
                app.open_worlds();browser=app.world_browser;ready(browser)
                browser.confirm();wait_preview(app)
                self.assertIsNone(app.world_browser)
                self.assertEqual(originals(root,app.selected_theme()),("Test World",self.images))
                self.assertEqual(load_settings(root),before)
        finally:
            if app is not None:close_app(app)
            else:win.destroy()

    def test_native_catalog_review_cancel_and_exact_commit(self):
        from unittest.mock import patch
        from shiftme.native_portability import NativePortability,included_catalog
        from shiftme.runtime_session import RuntimeProfileSession
        build(self.repo,self.output)
        root=Path(self.tmp.name)/"native-profile"
        root.mkdir()
        initial=Settings()
        save_settings(root,initial)
        session=RuntimeProfileSession(root,initial,None)
        self.addCleanup(session.close)
        port=NativePortability(session)
        with patch("shiftme.native_portability.included_root",return_value=self.output),patch("shiftme.personal_worlds.included_root",return_value=self.output):
            catalog=included_catalog()
            self.assertEqual(catalog["status"],STATUS)
            self.assertEqual(catalog["worlds"],[{"file":"test-world.shiftme","name":"Test World"}])
            with self.assertRaises(ValueError):port.included("../other.shiftme")
            review=port.included("test-world.shiftme")
            self.assertEqual(len(review["collections"][0]["phases"]),6)
            self.assertFalse((root/"themes").exists())
            port.cancel()
            with self.assertRaises(ValueError):port.commit([0])
            port.included("test-world.shiftme")
            result=port.commit([0])
            ident=result["collections"][0]["id"]
            self.assertEqual(originals(root,ident),("Test World",self.images))
            self.assertEqual(load_settings(root),initial)
            port.included("test-world.shiftme")
            self.assertFalse(port.commit([0])["collections"][0]["added"])

    def test_package_tampering_extra_file_and_wrong_receipt_fail_closed(self):
        build(self.repo, self.output)
        bundle = Path(self.tmp.name) / "dist"
        packaged = bundle / "_internal" / "personal-worlds"
        shutil.copytree(self.output, packaged)
        self.assertEqual(verify_packaged(self.output, bundle), 1)
        manifest = packaged / "manifest.json"
        data = json.loads(manifest.read_text())
        data["packs"][0]["phases"]["dawn"] = "0" * 64
        manifest.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            inspect_included(packaged)
        with self.assertRaises(ValueError):
            verify_packaged(self.output, bundle)
        manifest.write_bytes((self.output/"manifest.json").read_bytes())
        extra = packaged / "extra.txt"
        extra.write_text("unexpected")
        with self.assertRaises(ValueError):
            inspect_included(packaged)
        extra.unlink()
        archive = packaged / "test-world.shiftme"
        with archive.open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaises(ValueError):
            verify_packaged(self.output, bundle)
        with self.assertRaises(ValueError):
            inspect_included(packaged)

    def test_wrong_source_manifest_blocks_build_without_partial_output(self):
        data = json.loads(self.selection.read_text())
        data["worlds"][0]["manifest_sha256"] = "0" * 64
        self.selection.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            build(self.repo, self.output)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
