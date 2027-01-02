from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile
from shiftme.art import scene
from shiftme.core import PHASES,Settings,load_settings,save_settings
from shiftme.library import create_theme,originals,gallery_snapshot
from shiftme.runtime_session import RuntimeProfileSession
from shiftme.native_portability import NativePortability

class NativePortabilityTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.root=self.dir/"profile"
        self.images={p:scene(p,32,18) for p in PHASES}
        self.ident=create_theme(self.root,"Original",self.images)
        save_settings(self.root,Settings(theme=self.ident))
        self.session=RuntimeProfileSession(self.root,load_settings(self.root),None)
        self.addCleanup(self.session.close)
        self.port=NativePortability(self.session)

    def test_roundtrip_and_exact_reuse(self):
        path=self.dir/"collection.shiftme"
        self.assertTrue(self.port.export(self.ident,str(path))["exported"])
        expected=load_settings(self.root)
        before=gallery_snapshot(self.root)
        review=self.port.inspect(str(path))
        self.assertEqual(len(review["collections"][0]["phases"]),6)
        self.assertEqual(gallery_snapshot(self.root),before)
        result=self.port.commit([0])
        self.assertFalse(result["collections"][0]["added"])
        self.assertEqual(result["collections"][0]["id"],self.ident)
        self.assertEqual(load_settings(self.root),expected)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)
        with self.assertRaises(ValueError):self.port.commit([0])

    def test_zip_review_cancel_and_changed_bytes(self):
        pack=self.dir/"original.shiftme"
        self.port.export(self.ident,str(pack))
        lot=self.dir/"lot.zip"
        with zipfile.ZipFile(lot,"w") as z:z.write(pack,"original.shiftme")
        before=gallery_snapshot(self.root)
        self.port.inspect(str(lot))
        self.port.cancel()
        with self.assertRaises(ValueError):self.port.commit([0])
        self.port.inspect(str(lot))
        with lot.open("ab") as stream:stream.write(b"changed")
        with self.assertRaises((OSError,ValueError)):self.port.commit([0])
        self.assertEqual(gallery_snapshot(self.root),before)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)

    def test_backup_verified_and_no_overwrite(self):
        backup=self.dir/"full.shiftmelibrary"
        self.assertTrue(self.port.backup_export(str(backup))["exported"])
        original=backup.read_bytes()
        result=self.port.backup_verify(str(backup))
        self.assertTrue(result["verified"])
        self.assertEqual(result["collections"],["Original"])
        with self.assertRaises((OSError,ValueError)):self.port.backup_export(str(backup))
        self.assertEqual(backup.read_bytes(),original)
        self.assertEqual(load_settings(self.root).theme,self.ident)
