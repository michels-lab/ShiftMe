"""Six-phase specification and historical byte-preservation regressions."""
import json
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from shiftme.core import PHASES,LEGACY_PHASES,Schedule,Settings,load_settings,save_settings
from shiftme.art import scene
from shiftme.library import create_theme,originals,library_health,image_path,digest,manifest,theme_dir,require_complete
from shiftme.theme_draft import ThemeDraft
from shiftme.recovery import export_selected,import_selected,verify_bundle
from shiftme.full_backup import export_library,import_library,inspect_library
from shiftme.derived_repair import inspect_repair,repair_derived

class SixPhaseContract(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.root=self.base/"profile"
        self.images={p:scene(p,24,16) for p in PHASES}
        self.legacy={p:self.images[p] for p in LEGACY_PHASES}
    def test_every_boundary_and_midnight_wrap(self):
        self.assertEqual(len(PHASES),6)
        s=Schedule()
        self.assertEqual([s.phase(datetime(2026,12,9,h)) for h in (0,6,9,12,17,20)],list(PHASES))
        custom=Schedule(("01:00","05:00","08:00","11:30","16:45","21:00"))
        self.assertEqual(custom.phase(datetime(2026,12,9,0,59)),"night")
        self.assertEqual(custom.phase(datetime(2026,12,9,1)),"midnight")
        self.assertEqual(custom.phase(datetime(2026,12,9,11,30)),"noon")
        self.assertEqual(len(set(self.images.values())),6)
    def test_new_collection_cannot_save_four_or_five(self):
        for images in (self.legacy,{p:self.images[p] for p in PHASES[:-1]}):
            with self.assertRaises(ValueError):
                create_theme(self.root,"Incomplete",images)
        self.assertFalse(self.root.exists())
    def test_legacy_schedule_read_pauses_and_preserves_original_bytes(self):
        self.root.mkdir()
        path=self.root/"settings.json"
        old={"schema":2,"times":["05:00","08:00","18:00","21:00"],"theme":"horizon","automatic":True,"display_mode":"fill"}
        raw=json.dumps(old).encode()
        path.write_bytes(raw)
        migrated=load_settings(self.root)
        self.assertEqual(migrated.schedule.times,("00:00","05:00","08:00","12:00","18:00","21:00"))
        self.assertFalse(migrated.automatic)
        self.assertEqual(path.read_bytes(),raw)
        save_settings(self.root,migrated,expected=migrated)
        self.assertEqual(json.loads(path.read_bytes())["schema"],3)
        self.assertEqual((self.root/"settings.backup1.json").read_bytes(),raw)
    def test_legacy_uninsertable_schedule_pauses_with_defaults(self):
        old={"schema":1,"times":["00:00","00:01","00:02","00:03"],"theme":"horizon","automatic":True}
        self.assertEqual(Settings.decode(old),Settings())
    def test_legacy_completion_preserves_four_originals_and_marks_incomplete(self):
        ident=create_theme(self.root,"Old",self.legacy,historical=True)
        self.assertEqual(manifest(theme_dir(self.root,ident))["schema"],1)
        self.assertEqual(library_health(self.root)[0][1].phase_count,4)
        for phase in ("noon","midnight"):
            with self.assertRaisesRegex(ValueError,"4/6"):
                image_path(self.root,ident,phase)
        with self.assertRaisesRegex(ValueError,"4/6"):
            require_complete(self.root,ident)
        draft=ThemeDraft.duplicate(self.root,ident)
        self.assertFalse(draft.ready())
        self.assertEqual(set(draft.images),set(LEGACY_PHASES))
        for p in ("noon","midnight"):
            draft.replace(p,self.images[p],p)
        new=draft.commit(self.root)
        self.assertNotEqual(new,ident)
        self.assertEqual(originals(self.root,ident)[1],self.legacy)
        self.assertEqual(originals(self.root,new)[1],self.images)
        self.assertEqual(manifest(theme_dir(self.root,new))["schema"],2)
        require_complete(self.root,new)
    def test_old_selected_zip_and_mixed_full_backup(self):
        old=self.base/"old.shiftme"
        state={"schema":2,"times":["06:00","09:00","17:00","20:00"],"theme":"a"*32,"automatic":True,"display_mode":"system"}
        with zipfile.ZipFile(old,"w") as z:
            z.writestr("manifest.json",json.dumps({"schema":1,"product":"ShiftMe","name":"Old","settings":state,"sha256":{p:digest(v) for p,v in self.legacy.items()}}))
            for p,v in self.legacy.items():
                z.writestr(p+".image",v)
        restored=import_selected(self.root,old,Settings())
        self.assertFalse(restored.automatic)
        self.assertEqual(originals(self.root,restored.theme)[1],self.legacy)
        new=create_theme(self.root,"New",self.images)
        selected=Settings(theme=new)
        save_settings(self.root,selected)
        pack=self.base/"new.shiftme"
        export_selected(self.root,selected,pack)
        self.assertEqual(verify_bundle(pack)[2],self.images)
        full=self.base/"all.shiftmelibrary"
        export_library(self.root,selected,full)
        self.assertEqual(set(inspect_library(full)[1]),{"Old","New"})
        target=self.base/"restored"
        final,count=import_library(target,full,Settings())
        self.assertEqual(count,2)
        self.assertEqual(originals(target,final.theme)[1],self.images)
        old_id=next(t.id for t in library_health(target)[0] if t.name=="Old")
        self.assertEqual(originals(target,old_id)[1],self.legacy)
    def test_new_phase_derived_repair_preserves_exact_original(self):
        ident=create_theme(self.root,"Six",self.images)
        folder=theme_dir(self.root,ident)
        (folder/"noon.bmp").write_bytes(b"bad")
        plan=inspect_repair(self.root,ident)
        self.assertEqual([p[0] for p in plan.damaged],["noon"])
        count,_=repair_derived(self.root,plan,Settings())
        self.assertEqual(count,1)
        self.assertEqual(originals(self.root,ident)[1],self.images)
    def test_missing_manifest_does_not_downgrade_six_images(self):
        ident=create_theme(self.root,"Six",self.images)
        folder=theme_dir(self.root,ident)
        (folder/"manifest.json").unlink()
        self.assertEqual(library_health(self.root)[1],[ident])

if __name__=="__main__":
    unittest.main()
