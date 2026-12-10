import io,json,os,tempfile,unittest,zipfile
from pathlib import Path
from dataclasses import replace
from PIL import Image
from shiftme.core import Settings,Schedule,PHASES,save_settings,load_settings,theme_path
from shiftme.library import create_theme,list_themes,originals,normalize
from shiftme.recovery import export_selected,import_selected,verify_bundle,candidates,restore
from shiftme.locking import exclusive

def sample(fmt,color):
    out=io.BytesIO()
    Image.new("RGB",(48,32),color).save(out,format=fmt)
    return out.getvalue()

class LibraryRecovery(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"profile"
        self.images={p:sample("JPEG" if i%2 else "PNG",(i*40,30,90)) for i,p in enumerate(PHASES)}

    def theme(self,name="Original"):
        return create_theme(self.root,name,self.images)

    def test_named_gallery_and_original_bytes(self):
        a=self.theme()
        b=self.theme("Otro")
        self.assertNotEqual(a,b)
        self.assertEqual({t.name for t in list_themes(self.root)},{"Horizon","Original","Otro"})
        self.assertEqual(originals(self.root,a)[1],self.images)
        self.assertTrue(theme_path(self.root,b,"night").read_bytes().startswith(b"BM"))
        (self.root/"themes"/a/"day.bmp").write_bytes(b"bad")
        self.assertNotIn(a,[t.id for t in list_themes(self.root)])
        with self.assertRaises(ValueError): theme_path(self.root,a,"day")
        self.assertEqual((self.root/"themes"/a/"day.bmp").read_bytes(),b"bad")

    def test_bad_import_leaves_no_partial_theme(self):
        self.theme()
        with self.assertRaises(ValueError): create_theme(self.root,"Broken",self.images|{"night":b"bad"})
        self.assertEqual(len(list_themes(self.root)),2)
        self.assertEqual(len(list((self.root/"themes").iterdir())),1)

    def test_limits(self):
        with self.assertRaises(ValueError): normalize(b"invalid")
        out=io.BytesIO()
        Image.new("RGB",(8193,1)).save(out,format="PNG")
        with self.assertRaises(ValueError): normalize(out.getvalue())
        with self.assertRaises(ValueError): create_theme(self.root," ",self.images)

    def test_export_roundtrip_and_no_clobber(self):
        s=Settings(Schedule(("00:30","05:00","08:00","12:30","18:00","21:00")),self.theme(),True)
        save_settings(self.root,s)
        dest=Path(self.tmp.name)/"one.shiftme"
        export_selected(self.root,s,dest)
        original=dest.read_bytes()
        with self.assertRaises(FileExistsError): export_selected(self.root,s,dest)
        self.assertEqual(dest.read_bytes(),original)
        restored=import_selected(self.root,dest,s)
        self.assertFalse(restored.automatic)
        self.assertNotEqual(restored.theme,s.theme)
        self.assertEqual(restored.schedule,s.schedule)
        self.assertEqual(originals(self.root,restored.theme)[1],self.images)
        self.assertEqual(load_settings(self.root),restored)

    def test_reject_foreign_or_tampered_bundle(self):
        dest=Path(self.tmp.name)/"evil.shiftme"
        with zipfile.ZipFile(dest,"w") as z:
            z.writestr("manifest.json","{}")
            z.writestr("../settings.json","evil")
        with self.assertRaises(ValueError): verify_bundle(dest)
        self.assertFalse(self.root.exists())
        s=Settings(theme=self.theme())
        save_settings(self.root,s)
        dest.unlink()
        export_selected(self.root,s,dest)
        with zipfile.ZipFile(dest,"a") as z:
            z.writestr("day.image",b"bad")
        with self.assertRaises(ValueError): verify_bundle(dest)

    def test_restore_explicit_disabled_and_preserves_corrupt_bytes(self):
        s=Settings(theme=self.theme(),automatic=True)
        save_settings(self.root,s)
        save_settings(self.root,Settings())
        p=self.root/"settings.json"
        p.write_bytes(b"{broken")
        slot,old,state=candidates(self.root)[0]
        self.assertTrue(old.automatic)
        restored=restore(self.root,slot,state)
        self.assertFalse(restored.automatic)
        self.assertEqual(restored.theme,s.theme)
        self.assertEqual(load_settings(self.root),restored)
        self.assertEqual(next((self.root/"recovery").iterdir()).read_bytes(),b"{broken")
        with self.assertRaises(ValueError): restore(self.root,slot,state)

    def test_stale_recovery_and_concurrent_writer(self):
        save_settings(self.root,Settings(automatic=True))
        save_settings(self.root,Settings())
        with self.assertRaises(ValueError): save_settings(self.root,Settings(),expected=Settings(automatic=True))
        with exclusive(self.root/"settings.lock"):
            with self.assertRaises(RuntimeError): save_settings(self.root,Settings())
        (self.root/"settings.json").unlink()
        slot,_,state=candidates(self.root)[0]
        (self.root/slot).write_text("{}")
        with self.assertRaises(ValueError): restore(self.root,slot,state)
        self.assertFalse((self.root/"settings.json").exists())

    def test_cache_cleanup_does_not_remove_theme(self):
        s=Settings(theme=self.theme())
        save_settings(self.root,s)
        cache=self.root/"generated"
        cache.mkdir()
        (cache/"old.bmp").write_bytes(b"x")
        (cache/"old.bmp").unlink()
        self.assertEqual(load_settings(self.root),s)
        self.assertEqual(originals(self.root,s.theme)[1],self.images)

if __name__=="__main__":
    unittest.main()
