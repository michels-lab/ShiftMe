import tempfile
import unittest
import zipfile
import json
from pathlib import Path
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES,Settings,Schedule,save_settings,load_settings
from shiftme.library import create_theme,list_themes,originals
from shiftme.full_backup import export_library,import_library,inspect_library
from shiftme.recovery import candidates,restore

class FullLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"profile"
        self.archive=Path(self.tmp.name)/"library.shiftmelibrary"
        self.images={p:scene(p,16,16) for p in PHASES}
        self.a=create_theme(self.root,"First",self.images)
        self.b=create_theme(self.root,"Inactive",self.images)
        self.settings=Settings(Schedule(("00:30","05:00","08:00","12:30","18:00","21:00")),self.a,True)
        save_settings(self.root,self.settings)
    def test_full_library_roundtrip_and_no_clobber(self):
        export_library(self.root,self.settings,self.archive)
        old=self.archive.read_bytes()
        with self.assertRaises(ValueError): export_library(self.root,self.settings,self.archive)
        self.assertEqual(self.archive.read_bytes(),old)
        _,names=inspect_library(self.archive)
        self.assertEqual(set(names),{"First","Inactive"})
        target=Path(self.tmp.name)/"new-profile"
        existing=create_theme(target,"Existing",self.images)
        result,count=import_library(target,self.archive,Settings())
        self.assertEqual(count,2)
        self.assertFalse(result.automatic)
        self.assertEqual(result.schedule,self.settings.schedule)
        self.assertEqual(load_settings(target),result)
        self.assertEqual({t.name for t in list_themes(target)},{"Horizon","Existing","First","Inactive"})
        self.assertEqual(originals(target,existing)[1],self.images)
        self.assertEqual(originals(target,result.theme),("First",self.images))
    def test_inactive_corruption_is_not_silently_omitted(self):
        (self.root/"themes"/self.b/"night.original").write_bytes(b"bad")
        with self.assertRaises(ValueError): export_library(self.root,self.settings,self.archive)
        self.assertFalse(self.archive.exists())
    def test_archive_tamper_and_traversal_never_modify_profile(self):
        export_library(self.root,self.settings,self.archive)
        with zipfile.ZipFile(self.archive,"a") as z:
            z.writestr("../evil",b"x")
        before={p.name for p in (self.root/"themes").iterdir()}
        with self.assertRaises(ValueError): import_library(self.root,self.archive,self.settings)
        self.assertEqual({p.name for p in (self.root/"themes").iterdir()},before)
        self.assertEqual(load_settings(self.root),self.settings)
    def test_failed_decode_before_promotion(self):
        export_library(self.root,self.settings,self.archive)
        target=Path(self.tmp.name)/"new"
        with patch("shiftme.full_backup.create_theme",side_effect=ValueError("decoder failure")):
            with self.assertRaises(ValueError): import_library(target,self.archive,Settings())
        self.assertFalse((target/"themes").exists())
        self.assertFalse((target/"settings.json").exists())
    def test_confirmation_bound_to_previewed_archive(self):
        export_library(self.root,self.settings,self.archive)
        _,_,receipt=inspect_library(self.archive,with_receipt=True)
        other=Path(self.tmp.name)/"other.shiftmelibrary"
        s2=Settings(theme=self.b)
        save_settings(self.root,s2)
        export_library(self.root,s2,other)
        other.replace(self.archive)
        target=Path(self.tmp.name)/"new"
        with self.assertRaisesRegex(ValueError,"changed after preview"):
            import_library(target,self.archive,Settings(),expected_digest=receipt)
        self.assertFalse((target/"themes").exists())
        self.assertFalse((target/"settings.json").exists())

    def test_stale_expected_settings(self):
        export_library(self.root,self.settings,self.archive)
        with self.assertRaises(ValueError): import_library(self.root,self.archive,Settings())
        self.assertEqual(load_settings(self.root),self.settings)
    def test_restore_second_generation_and_next_save(self):
        save_settings(self.root,Settings())
        save_settings(self.root,Settings(automatic=True))
        p=self.root/"settings.json"
        b1=self.root/"settings.backup1.json"
        b2=self.root/"settings.backup2.json"
        good=b2.read_bytes()
        b1.write_bytes(b"{damaged backup")
        p.write_bytes(b"{damaged primary")
        slot,_,receipt=candidates(self.root)[0]
        self.assertEqual(slot,"settings.backup2.json")
        recovered=restore(self.root,slot,receipt)
        self.assertFalse(recovered.automatic)
        save_settings(self.root,Settings(),expected=recovered)
        self.assertEqual(b2.read_bytes(),good)
        archived={x.read_bytes() for x in (self.root/"recovery").iterdir()}
        self.assertIn(b"{damaged backup",archived)
        self.assertIn(b"{damaged primary",archived)
    def test_failed_disk_write_preserves_primary(self):
        before=(self.root/"settings.json").read_bytes()
        with patch("shiftme.core.atomic_bytes",side_effect=OSError("disk full")):
            with self.assertRaises(OSError): save_settings(self.root,Settings(),expected=self.settings)
        self.assertEqual((self.root/"settings.json").read_bytes(),before)

    def test_combined_capacity_checked_before_staging_or_promotion(self):
        export_library(self.root,self.settings,self.archive)
        before=set((self.root/"themes").iterdir())
        with patch("shiftme.library.MAX_THEMES",3):
            with self.assertRaisesRegex(ValueError,"límite de respaldo"):
                import_library(self.root,self.archive,self.settings)
        self.assertEqual(set((self.root/"themes").iterdir()),before)
        self.assertEqual(load_settings(self.root),self.settings)

    def test_preview_decodes_hash_consistent_images_before_consent(self):
        import hashlib
        export_library(self.root,self.settings,self.archive)
        with zipfile.ZipFile(self.archive) as z:
            files={name:z.read(name) for name in z.namelist()}
        data=json.loads(files["manifest.json"])
        row=data["themes"][0]
        bad=b"not an image"
        row["sha256"]["day"]=hashlib.sha256(bad).hexdigest()
        files[row["id"]+"/day.image"]=bad
        files["manifest.json"]=json.dumps(data)
        with zipfile.ZipFile(self.archive,"w") as z:
            for name,value in files.items(): z.writestr(name,value)
        with self.assertRaises(ValueError):
            inspect_library(self.archive,with_receipt=True)
        self.assertEqual(load_settings(self.root),self.settings)

if __name__=="__main__":
    unittest.main()
