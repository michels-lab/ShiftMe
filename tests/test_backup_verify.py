import tempfile
import unittest
from pathlib import Path
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import create_theme,originals
from shiftme.full_backup import export_library
from shiftme.recovery import export_selected
from shiftme.backup_verify import verify_backup,summary
from shiftme.archive_preview import PreviewCancelled
from shiftme.locking import exclusive

class PortableVerification(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name); self.root=self.base/"profile"
        self.images={p:scene(p,32,18) for p in PHASES}
        self.ident=create_theme(self.root,"Verify fixture",self.images)
        self.settings=Settings(theme=self.ident,automatic=True,display_mode="fit")
        save_settings(self.root,self.settings)
        self.full=self.base/"library.shiftmelibrary"
        self.one=self.base/"theme.shiftme"
        export_library(self.root,self.settings,self.full)
        export_selected(self.root,self.settings,self.one)
    def test_full_and_selected_match_without_import_or_pause(self):
        before=(self.root/"settings.json").read_bytes()
        for path in (self.full,self.one):
            result=verify_backup(self.root,path)
            self.assertEqual(result.comparison,"match")
            self.assertEqual(result.collections,1)
            self.assertEqual(len(result.sha256),64)
            self.assertIn("No se importó",summary(result))
        self.assertEqual((self.root/"settings.json").read_bytes(),before)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)
        self.assertTrue(load_settings(self.root).automatic)
    def test_changed_profile_does_not_mark_valid_backup_corrupt(self):
        save_settings(self.root,Settings(theme=self.ident,automatic=False,display_mode="fit"))
        for path in (self.full,self.one):
            self.assertEqual(verify_backup(self.root,path).comparison,"different")
    def test_absent_and_busy_profile_remain_unmodified(self):
        missing=self.base/"missing"
        self.assertEqual(verify_backup(missing,self.full).comparison,"unavailable")
        self.assertFalse(missing.exists())
        with exclusive(self.root/"settings.lock"):
            self.assertEqual(verify_backup(self.root,self.one).comparison,"unavailable")
    def test_corrupt_archive_fails_without_mutation(self):
        before=(self.root/"settings.json").read_bytes()
        self.full.write_bytes(b"corrupt")
        import zipfile
        with self.assertRaises((ValueError,zipfile.BadZipFile)):
            verify_backup(self.root,self.full)
        self.assertEqual((self.root/"settings.json").read_bytes(),before)
    def test_cancellation_not_misrepresented_as_valid(self):
        def cancel(label,done,total):
            if label=="Comparando con el perfil guardado":
                raise PreviewCancelled("fixture")
        with self.assertRaises(PreviewCancelled):
            verify_backup(self.root,self.full,progress=cancel)

    def test_zip_lot_is_verified_without_import_and_compares_all_durable_originals(self):
        import hashlib
        from shiftme.collection_export import export_collection_lot
        from shiftme.collection_transport import inspect_selection, add_selection
        second=create_theme(self.root,"Second fixture",self.images)
        lot=self.base/"exchange.zip"
        export_collection_lot(self.root,(self.ident,second),self.settings,lot)
        before=(self.root/"settings.json").read_bytes()
        result=verify_backup(self.root,lot)
        self.assertEqual((result.kind,result.collections,result.matched,result.comparison),("lot",2,2,"contained"))
        self.assertEqual(result.sha256,hashlib.sha256(lot.read_bytes()).hexdigest())
        self.assertIn("2 de 2",summary(result))
        self.assertIn("no es un respaldo",summary(result))
        # Derived damage is not loss of an original and must not mask backup validity.
        (self.root/"themes"/self.ident/"day.bmp").write_bytes(b"damaged")
        self.assertEqual(verify_backup(self.root,lot).matched,2)
        self.assertEqual((self.root/"settings.json").read_bytes(),before)
        target=self.base/"other"
        target.mkdir()
        result=verify_backup(target,lot)
        self.assertEqual((result.matched,result.comparison),(0,"different"))
        selection=inspect_selection((lot,))
        add_selection(target,selection,Settings(),indices=(1,))
        result=verify_backup(target,lot)
        self.assertEqual((result.matched,result.comparison),(1,"partial"))
        self.assertFalse((target/"settings.json").exists())
        self.assertTrue(load_settings(self.root).automatic)

    def test_zip_validity_is_separate_from_local_comparison_and_cancellation(self):
        from shiftme.collection_export import export_collection_lot
        lot=self.base/"lot.zip"
        export_collection_lot(self.root,(self.ident,),self.settings,lot)
        missing=self.base/"absent"
        self.assertEqual(verify_backup(missing,lot).comparison,"unavailable")
        self.assertFalse(missing.exists())
        with exclusive(self.root/"settings.lock"):
            self.assertIsNone(verify_backup(self.root,lot).matched)
        def cancel(label,done,total):
            if label.startswith("Verificando seis originales"):
                raise PreviewCancelled("fixture")
        with self.assertRaises(PreviewCancelled):
            verify_backup(self.root,lot,progress=cancel)
        (self.root/"themes"/self.ident/"day.original").write_bytes(b"corrupt")
        self.assertEqual(verify_backup(self.root,lot).comparison,"unavailable")
        self.assertTrue(load_settings(self.root).automatic)

    def test_zip_with_foreign_or_corrupt_member_fails(self):
        import zipfile
        lot=self.base/"bad.zip"
        with zipfile.ZipFile(lot,"w") as archive:
            archive.write(self.one,"valid.shiftme")
            archive.writestr("broken.shiftme",b"invalid zip content")
        with self.assertRaises((ValueError,zipfile.BadZipFile)):
            verify_backup(self.root,lot)
        self.assertTrue(load_settings(self.root).automatic)
