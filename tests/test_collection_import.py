"""A pack is not a settings restore: byte preservation and explicit preview."""
import gc
from io import BytesIO
from PIL import Image
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
import stat
from unittest.mock import patch

from shiftme.art import scene
from shiftme.collection_import import inspect_collection, add_collection, inspect_collections, add_collections
from shiftme.collection_transport import inspect_selection, add_selection, selected_indices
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

    def zip_lot(self, entries):
        path = self.base/"lot.zip"
        with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_STORED) as archive:
            for name,data in entries:
                archive.writestr(name,data)
        return path

    def preview_pack(self, world):
        ident=create_theme(self.source,world+" — vista previa",self.images)
        settings=Settings(theme=ident)
        save_settings(self.source,settings)
        path=self.base/(world.replace(" ","-")+".shiftme")
        export_selected(self.source,settings,path)
        return path

    def preview_lot(self, packs, *, extra=()):
        rows, entries = [], []
        for world, filename, path in packs:
            data = path.read_bytes()
            rows.append({"world":world,"file":filename,"bytes":len(data),
                         "sha256":hashlib.sha256(data).hexdigest()})
            entries.append((filename,data))
        manifest={"status":"preview_only_not_official","revision":12,"packs":rows}
        return self.zip_lot([("manifest.json",json.dumps(manifest).encode()),
                             ("LEEME.txt",b"Vista previa local no oficial."),
                             *entries,*extra])

    def test_v12_preview_lot_is_verified_labeled_and_imported_without_settings_changes(self):
        first=self.preview_pack("Living World")
        second=self.preview_pack("Another World")
        lot=self.preview_lot((("Living World","world.shiftme",first),
                              ("Another World","another.shiftme",second)))
        before=self.preferences()
        ids=set((self.root/"themes").iterdir())
        original_lot=lot.read_bytes()
        selection=inspect_selection((lot,))
        self.assertEqual([preview.name for preview in selection.previews],
                         ["Living World — vista previa","Another World — vista previa"])
        self.assertEqual(selection.expected_names,
                         ("Living World — vista previa","Another World — vista previa"))
        self.assertTrue(all(label.startswith("Vista previa no oficial · ")
                            for label in selection.labels))
        self.assertEqual(set((self.root/"themes").iterdir()),ids)
        results=add_selection(self.root,selection,self.current,indices=(1,))
        self.assertEqual([result.name for result in results],["Another World — vista previa"])
        self.assertEqual(originals(self.root,results[0].ident),
                         ("Another World — vista previa",self.images))
        self.assertEqual(self.preferences(),before)
        self.assertEqual(set((self.root/"themes").iterdir()),ids|{theme_dir(self.root,results[0].ident)})
        self.assertEqual(lot.read_bytes(),original_lot)

    def test_v12_preview_rejects_bad_hash_undeclared_files_and_name_mismatch(self):
        first=self.preview_pack("Living World")
        second=self.preview_pack("Another World")
        packs=(("Living World","world.shiftme",first),
               ("Another World","another.shiftme",second))
        before=self.preferences()
        ids=set((self.root/"themes").iterdir())
        invalid_lot=self.preview_lot(packs,extra=(("unlisted.txt",b"not a package"),))
        with self.assertRaisesRegex(ValueError,"no declarados"):
            inspect_selection((invalid_lot,))
        invalid_lot=self.preview_lot((("Living World","world.shiftme",first),))
        with zipfile.ZipFile(invalid_lot) as archive:
            manifest=json.loads(archive.read("manifest.json"))
            manifest["packs"][0]["sha256"]="0"*64
            entries=[("manifest.json",json.dumps(manifest).encode()),
                     ("LEEME.txt",archive.read("LEEME.txt")),
                     ("world.shiftme",archive.read("world.shiftme"))]
        invalid_lot=self.zip_lot(entries)
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            inspect_selection((invalid_lot,))
        invalid_lot=self.preview_lot((("Misleading name","world.shiftme",first),))
        with self.assertRaisesRegex(ValueError,"nombre del paquete"):
            inspect_selection((invalid_lot,))
        self.assertEqual(self.preferences(),before)
        self.assertEqual(set((self.root/"themes").iterdir()),ids)

    def test_zip_and_individual_pack_mixed_import_preserves_preferences(self):
        second=self.second_pack()
        lot=self.zip_lot([("world.shiftme",self.path.read_bytes()),
                          ("another.shiftme",second.read_bytes())])
        before=self.preferences()
        original_lot=lot.read_bytes()
        ids=set((self.root/"themes").iterdir())
        selection=inspect_selection((lot,self.path))
        self.assertEqual([v.name for v in selection.previews],
                         ["Living World","Another World","Living World"])
        self.assertEqual(set((self.root/"themes").iterdir()),ids)
        self.assertEqual(selection.labels,("lot.zip / world.shiftme",
                         "lot.zip / another.shiftme","world.shiftme"))
        results=add_selection(self.root,selection,self.current)
        self.assertEqual([r.added for r in results],[True,True,False])
        self.assertEqual(originals(self.root,results[1].ident),("Another World",self.images))
        self.assertFalse(any(r.added for r in add_selection(self.root,selection,self.current)))
        self.assertEqual(lot.read_bytes(),original_lot)
        self.assertEqual(self.preferences(),before)

    def test_selective_zip_import_only_publishes_included_positions(self):
        second=self.second_pack()
        lot=self.zip_lot([("world.shiftme",self.path.read_bytes()),
                          ("another.shiftme",second.read_bytes())])
        before=self.preferences()
        ids=set((self.root/"themes").iterdir())
        selection=inspect_selection((lot,self.path))
        results=add_selection(self.root,selection,self.current,indices=(1,))
        self.assertEqual([r.name for r in results],["Another World"])
        self.assertEqual(len(set((self.root/"themes").iterdir())-ids),1)
        self.assertEqual(originals(self.root,results[0].ident),("Another World",self.images))
        self.assertEqual(self.preferences(),before)
        self.assertFalse(add_selection(self.root,selection,self.current,indices=(1,))[0].added)

    def test_invalid_selection_positions_fail_before_any_write(self):
        selection=inspect_selection((self.path,))
        before=self.preferences()
        ids=set((self.root/"themes").iterdir())
        for invalid in ((),(-1,),(1,),(True,),(0,0),("0",)):
            with self.subTest(indices=invalid), self.assertRaises(ValueError):
                add_selection(self.root,selection,self.current,indices=invalid)
        self.assertEqual(self.preferences(),before)
        self.assertEqual(set((self.root/"themes").iterdir()),ids)
        self.assertEqual(selected_indices((2,0),3),(0,2))

    def test_selective_import_rechecks_whole_zip(self):
        second=self.second_pack()
        lot=self.zip_lot([("world.shiftme",self.path.read_bytes()),
                          ("another.shiftme",second.read_bytes())])
        selection=inspect_selection((lot,))
        ids=set((self.root/"themes").iterdir())
        self.zip_lot([("world.shiftme",self.path.read_bytes()),
                      ("another.shiftme",self.path.read_bytes())])
        with self.assertRaisesRegex(ValueError,"ZIP cambió"):
            add_selection(self.root,selection,self.current,indices=(0,))
        self.assertEqual(set((self.root/"themes").iterdir()),ids)

    def test_preview_reports_encoded_and_render_sizes_separately(self):
        from shiftme.collection_review import dimension_text
        out=BytesIO()
        Image.new("RGB",(120,60),(15,40,90)).save(out,"PNG")
        frames={**self.images,"day":out.getvalue()}
        ident=create_theme(self.source,"Large original",frames)
        state=Settings(theme=ident)
        save_settings(self.source,state)
        path=self.base/"large.shiftme"
        export_selected(self.source,state,path)
        with patch("shiftme.library.MAX_BMP_SIDE",64):
            preview=inspect_collection(path)
        frame=next(f for f in preview.phases if f.phase=="day")
        self.assertEqual(frame.dimensions,(120,60))
        self.assertEqual(frame.render_dimensions,(64,32))
        self.assertIn("Original: 120 × 60",dimension_text(frame))
        self.assertIn("Fondo: 64 × 32",dimension_text(frame))

    def test_changed_zip_after_review_blocks_entire_mixed_selection(self):
        second=self.second_pack()
        lot=self.zip_lot([("another.shiftme",second.read_bytes())])
        selection=inspect_selection((self.path,lot))
        before=self.preferences()
        ids=set((self.root/"themes").iterdir())
        with lot.open("ab") as handle:
            handle.write(b"changed after review")
        with self.assertRaisesRegex(ValueError,"ZIP cambió"):
            add_selection(self.root,selection,self.current)
        self.assertEqual(self.preferences(),before)
        self.assertEqual(set((self.root/"themes").iterdir()),ids)

    def test_changed_individual_pack_after_zip_review_blocks_all(self):
        second=self.second_pack()
        lot=self.zip_lot([("another.shiftme",second.read_bytes())])
        selection=inspect_selection((lot,self.path))
        ids=set((self.root/"themes").iterdir())
        with self.path.open("ab") as handle:
            handle.write(b"changed")
        with self.assertRaises(ValueError):
            add_selection(self.root,selection,self.current)
        self.assertEqual(set((self.root/"themes").iterdir()),ids)

    def test_zip_rejects_unsafe_members_duplicates_and_unrelated_files(self):
        data=self.path.read_bytes()
        for entries in ([("../world.shiftme",data)],
                        [("folder/world.shiftme",data)],
                        [("world.shiftme",data),("WORLD.SHIFTME",data)],
                        [("world.shiftme",data),("readme.txt",b"notes")],
                        [("other.zip",data)]):
            with self.subTest(entries=[name for name,_ in entries]):
                lot=self.zip_lot(entries)
                with self.assertRaisesRegex(ValueError,"solo paquetes"):
                    inspect_selection((lot,))
        info=zipfile.ZipInfo("linked.shiftme")
        info.create_system=3
        info.external_attr=(stat.S_IFLNK|0o777)<<16
        lot=self.zip_lot([(info,data)])
        with self.assertRaisesRegex(ValueError,"solo paquetes"):
            inspect_selection((lot,))

    def test_zip_central_directory_preflight_rejects_forged_size(self):
        lot=self.zip_lot([("world.shiftme",self.path.read_bytes())])
        data=bytearray(lot.read_bytes())
        pos=data.rfind(b"PK\x05\x06")
        data[pos+12:pos+16]=(3*1024*1024).to_bytes(4,"little")
        lot.write_bytes(data)
        with self.assertRaisesRegex(ValueError,"directorio"):
            inspect_selection((lot,))

    def test_prefixed_zip_with_adjusted_offsets_is_rejected(self):
        import struct
        lot=self.base/"prefixed.zip"
        with zipfile.ZipFile(lot,"w") as z:
            z.write(self.path,"world.shiftme")
        raw=bytearray(lot.read_bytes())
        eocd=raw.rfind(b"PK\x05\x06")
        central=struct.unpack_from("<L",raw,eocd+16)[0]
        prefix=b"MZ executable-style prefix"
        # Construct a coherent ZIP with all offsets adjusted, not merely a
        # dangling prefix that the previous end-directory check would reject.
        struct.pack_into("<L",raw,central+42,len(prefix))
        struct.pack_into("<L",raw,eocd+16,central+len(prefix))
        lot.write_bytes(prefix+raw)
        with zipfile.ZipFile(lot) as z:
            self.assertEqual(z.read("world.shiftme"),self.path.read_bytes())
        before=self.preferences()
        with self.assertRaisesRegex(ValueError,"prefijo"):
            inspect_selection((lot,))
        self.assertEqual(self.preferences(),before)

    def test_zip_rejects_bad_inner_pack_before_any_consent(self):
        lot=self.zip_lot([("world.shiftme",self.path.read_bytes()),
                          ("invalid.shiftme",b"not a portable archive")])
        ids=set((self.root/"themes").iterdir())
        with self.assertRaises((ValueError,zipfile.BadZipFile)):
            inspect_selection((lot,))
        self.assertEqual(set((self.root/"themes").iterdir()),ids)

    def test_zip_transport_limits_and_combined_collection_capacity(self):
        second=self.second_pack()
        lot=self.zip_lot([("world.shiftme",self.path.read_bytes()),
                          ("another.shiftme",second.read_bytes())])
        with patch("shiftme.collection_transport.MAX_THEMES",1):
            with self.assertRaises(ValueError):
                inspect_selection((lot,))
        with patch("shiftme.collection_transport.TRANSPORT_LIMIT",10):
            with self.assertRaises(ValueError):
                inspect_selection((lot,))
        selection=inspect_selection((lot,))
        ids=set((self.root/"themes").iterdir())
        before=self.preferences()
        with patch("shiftme.library.MAX_THEMES",2):
            with self.assertRaises(ValueError):
                add_selection(self.root,selection,self.current)
        self.assertEqual(set((self.root/"themes").iterdir()),ids)
        self.assertEqual(self.preferences(),before)

    def test_cancelled_transport_cleans_temporary_members(self):
        lot=self.zip_lot([("world.shiftme",self.path.read_bytes())])
        with tempfile.TemporaryDirectory() as work:
            original=tempfile.TemporaryDirectory
            def private(**kwargs):
                return original(dir=work,**kwargs)
            def cancel(label,done,total):
                if label.startswith("Leyendo"):
                    raise RuntimeError("cancelled")
            with patch("shiftme.collection_transport.tempfile.TemporaryDirectory",side_effect=private):
                with self.assertRaisesRegex(RuntimeError,"cancelled"):
                    inspect_selection((lot,),progress=cancel)
            self.assertEqual(list(Path(work).iterdir()),[])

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
            preview_ident=create_theme(source,"Living World — vista previa",images)
            preview_settings=Settings(theme=preview_ident)
            save_settings(source,preview_settings)
            preview_pack=base/"preview.shiftme"
            export_selected(source,preview_settings,preview_pack)
            lot=base/"worlds.zip"
            with zipfile.ZipFile(lot,"w") as archive_zip:
                archive_zip.write(archive,"world.shiftme")
            package_data=preview_pack.read_bytes()
            preview_manifest={"status":"preview_only_not_official","revision":12,
                "packs":[{"world":"Living World","file":"world.shiftme",
                          "bytes":len(package_data),
                          "sha256":hashlib.sha256(package_data).hexdigest()}]}
            preview_lot=base/"previews.zip"
            with zipfile.ZipFile(preview_lot,"w") as archive_zip:
                archive_zip.writestr("manifest.json",json.dumps(preview_manifest).encode())
                archive_zip.writestr("LEEME.txt",b"Vista previa local no oficial.")
                archive_zip.writestr("world.shiftme",package_data)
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
                review=CollectionReview(window,preview,additional=(preview,),sources=("a.zip / first.shiftme","b.zip / second.shiftme"))
                review.selector.current(1)
                review.show_preview(1)
                window.update()
                self.assertEqual(len(review.photos),6)
                self.assertTrue(review.confirm_button.winfo_ismapped())
                self.assertEqual(review.source_label.cget("text"),"b.zip / second.shiftme")
                review.include_all(False)
                self.assertEqual(str(review.confirm_button.cget("state")),"disabled")
                review.confirm()
                self.assertFalse(review.result)
                review.include_var.set(True)
                review.toggle_current()
                self.assertEqual(str(review.confirm_button.cget("state")),"normal")
                review.confirm()
                self.assertTrue(review.result)
                self.assertEqual(review.selected_indices,(1,))
                with patch("shiftme.__main__.filedialog.askopenfilenames",return_value=(str(lot),)), \
                     patch("shiftme.__main__.ask_collections",return_value=()):
                    app.add_portable_collection()
                self.assertEqual(len(list((root/"themes").iterdir())),1)
                with patch("shiftme.__main__.filedialog.askopenfilenames",return_value=(str(lot),)), \
                     patch("shiftme.__main__.ask_collections",return_value=(0,)):
                    app.add_portable_collection()
                self.assertEqual(len(list((root/"themes").iterdir())),2)
                self.assertNotIn("horizon",app.choices.values())
                def choose_preview(parent,previews,**kwargs):
                    self.assertEqual([item.name for item in previews],
                                     ["Living World — vista previa"])
                    self.assertIn("Vista previa no oficial",kwargs["sources"][0])
                    return (0,)
                with patch("shiftme.__main__.filedialog.askopenfilenames",
                           return_value=(str(preview_lot),)), \
                     patch("shiftme.__main__.ask_collections",side_effect=choose_preview):
                    app.add_portable_collection(preview_gallery=True)
                self.assertEqual(len(list((root/"themes").iterdir())),3)
                self.assertEqual(app.settings,settings)
                self.assertEqual(app.selected_theme(),active)
                self.assertEqual((root/"settings.json").read_bytes(),before)
                self.assertEqual(calls,[])
                shared=base/"shared.shiftme"
                app.theme_var.set(next(k for k,v in app.choices.items()
                                       if k.startswith("Living World [") and v!=active))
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
