import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from PIL import Image
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import originals,library_health,create_theme,digest
from shiftme.theme_draft import ThemeDraft
from shiftme.recovery import export_selected,inspect_selected,import_selected
from shiftme.locking import exclusive

def picture(color):
    out=io.BytesIO()
    Image.new("RGB",(36,24),color).save(out,"PNG")
    return out.getvalue()

class GalleryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name); self.root=self.base/"profile"
        self.images={p:picture((i*50,30,90)) for i,p in enumerate(PHASES)}
    def test_draft_snapshot_replacement_cancel_and_commit(self):
        draft=ThemeDraft("My collection")
        source=self.base/"one.png"; source.write_bytes(self.images["dawn"])
        selected=draft.choose("dawn",source)
        source.write_bytes(self.images["night"])
        with self.assertRaises(ValueError):
            draft.replace("dawn",b"bad","invalid")
        self.assertEqual(draft.images["dawn"],selected)
        self.assertFalse(draft.ready())
        self.assertFalse(self.root.exists())
        for phase in (p for p in PHASES if p!="dawn"):
            draft.replace(phase,self.images[phase],phase)
        self.assertTrue(draft.ready())
        ident=draft.commit(self.root)
        self.assertEqual(originals(self.root,ident)[1],self.images)
        self.assertFalse((self.root/"settings.json").exists())
    def test_duplicate_only_changes_new_collection(self):
        ident=create_theme(self.root,"Original",self.images)
        draft=ThemeDraft.duplicate(self.root,ident)
        draft.replace("night",self.images["dawn"],"Replacement")
        new=draft.commit(self.root)
        self.assertNotEqual(ident,new)
        self.assertEqual(originals(self.root,ident),("Original",self.images))
        self.assertEqual(originals(self.root,new)[1]["night"],self.images["dawn"])
        self.assertEqual(load_settings(self.root),Settings())
    def test_health_reports_damaged_without_deleting(self):
        ident=create_theme(self.root,"Original",self.images)
        bad=self.root/"themes"/ident/"day.bmp"; bad.write_bytes(b"bad")
        valid,damaged=library_health(self.root)
        self.assertEqual([x.id for x in valid],["horizon"])
        self.assertEqual(damaged,[ident])
        self.assertEqual(bad.read_bytes(),b"bad")
    def test_selected_preview_binds_exact_archive_and_pauses(self):
        ident=create_theme(self.root,"Original",self.images)
        state=Settings(theme=ident,automatic=True,display_mode="fit")
        save_settings(self.root,state)
        archive=self.base/"one.shiftme"
        export_selected(self.root,state,archive)
        settings,name,receipt=inspect_selected(archive)
        self.assertEqual((settings,name),(state,"Original"))
        original=archive.read_bytes()
        with archive.open("ab") as f: f.write(b"modified")
        with self.assertRaises(ValueError):
            import_selected(self.root,archive,state,expected_digest=receipt)
        self.assertEqual(load_settings(self.root),state)
        self.assertEqual(len(library_health(self.root)[0]),2)
        archive.write_bytes(original)
        with exclusive(self.root/"settings.lock"):
            with self.assertRaises(RuntimeError):
                import_selected(self.root,archive,state,expected_digest=receipt)
        self.assertEqual(len(library_health(self.root)[0]),2)
        restored=import_selected(self.root,archive,state,expected_digest=receipt)
        self.assertFalse(restored.automatic)
        self.assertEqual(restored.display_mode,"fit")
        self.assertEqual(originals(self.root,restored.theme)[1],self.images)
    def test_preview_rejects_hash_consistent_invalid_image(self):
        archive=self.base/"bad.shiftme"
        images={**self.images,"day":b"not an image"}
        state=Settings(theme="a"*32)
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("manifest.json",json.dumps({"schema":1,"product":"ShiftMe","name":"bad","settings":state.encode(),"sha256":{p:digest(v) for p,v in images.items()}}))
            for p,v in images.items(): z.writestr(p+".image",v)
        with self.assertRaises(ValueError):
            inspect_selected(archive)
        self.assertFalse(self.root.exists())
    def test_failed_settings_save_retains_complete_collection(self):
        ident=create_theme(self.root,"Original",self.images)
        state=Settings(theme=ident,automatic=True)
        save_settings(self.root,state)
        archive=self.base/"one.shiftme"
        export_selected(self.root,state,archive)
        _,_,receipt=inspect_selected(archive)
        with patch("shiftme.recovery._save_settings",side_effect=OSError("disk")):
            with self.assertRaisesRegex(ValueError,"se conservó"):
                import_selected(self.root,archive,state,expected_digest=receipt)
        self.assertEqual(load_settings(self.root),state)
        valid,damaged=library_health(self.root)
        self.assertEqual(len(valid),3)
        self.assertEqual(damaged,[])

    def test_recover_verified_originals_preserves_damaged_source(self):
        ident=create_theme(self.root,"Original",self.images)
        bad=self.root/"themes"/ident/"day.bmp"
        bad.write_bytes(b"bad derived bitmap")
        draft=ThemeDraft.recover(self.root,ident)
        self.assertTrue(draft.ready())
        repaired=draft.commit(self.root)
        self.assertNotEqual(repaired,ident)
        self.assertEqual(originals(self.root,repaired)[1],self.images)
        self.assertEqual(bad.read_bytes(),b"bad derived bitmap")
        self.assertEqual(library_health(self.root)[1],[ident])
        original=self.root/"themes"/ident/"day.original"
        original.write_bytes(b"damaged original")
        with self.assertRaisesRegex(ValueError,"Original integrity"):
            ThemeDraft.recover(self.root,ident)
        self.assertEqual(original.read_bytes(),b"damaged original")
        self.assertEqual(load_settings(self.root),Settings())

    def test_capacity_preflight_prevents_unbackable_collection(self):
        from shiftme.library import library_usage
        ident=create_theme(self.root,"Original",self.images)
        original_usage=library_usage(self.root)
        draft=ThemeDraft.duplicate(self.root,ident)
        with patch("shiftme.library.MAX_THEMES",1):
            with self.assertRaisesRegex(ValueError,"límite de respaldo"):
                draft.commit(self.root)
        with patch("shiftme.library.MAX_TOTAL",original_usage[1]*2+262144-1):
            with self.assertRaisesRegex(ValueError,"límite de respaldo"):
                draft.commit(self.root)
        self.assertEqual(library_usage(self.root),original_usage)
        self.assertEqual(originals(self.root,ident)[1],self.images)

    def test_batch_is_atomic_and_preserves_historical_draft_on_failure(self):
        draft=ThemeDraft("Batch")
        draft.replace("dawn",self.images["dawn"],"old")
        before=dict(draft.images)
        sources={}
        for phase in PHASES:
            p=self.base/(phase+".png")
            p.write_bytes(self.images[phase])
            sources[phase]=p
        sources["night"].write_bytes(b"broken")
        with self.assertRaises(ValueError):
            draft.read_batch(sources)
        self.assertEqual(draft.images,before)
        self.assertFalse(self.root.exists())
        sources["night"].write_bytes(self.images["night"])
        def cancel(label,done,total):
            if done>=2: raise ValueError("cancel fixture")
        with self.assertRaises(ValueError):
            draft.read_batch(sources,cancel)
        self.assertEqual(draft.images,before)
        items=draft.read_batch(sources)
        sources["day"].write_bytes(b"later changed")
        draft.apply_batch(items)
        self.assertTrue(draft.ready())
        draft.swap("dawn","night")
        self.assertEqual(draft.images["dawn"].data,self.images["night"])
        draft.clear("noon")
        self.assertFalse(draft.ready())
        draft.swap("day","noon")
        self.assertNotIn("day",draft.images)
        self.assertEqual(draft.images["noon"].data,self.images["day"])
        draft.apply_batch({"day":items["noon"]})
        ident=draft.commit(self.root)
        self.assertEqual(originals(self.root,ident)[1]["day"],self.images["noon"])
        self.assertFalse((self.root/"settings.json").exists())

    def test_batch_rejects_duplicate_paths_and_bad_mapping(self):
        p=self.base/"x.png"; p.write_bytes(self.images["dawn"])
        for mapping in ({},{"unknown":p},{"day":p,"night":p}):
            with self.assertRaises(ValueError):
                ThemeDraft.read_batch(mapping)
