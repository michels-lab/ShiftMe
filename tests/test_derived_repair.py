import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.library import create_theme,originals,library_health,durable_originals
from shiftme.derived_repair import inspect_repair,repair_derived
from shiftme.recovery import export_selected,inspect_selected,import_selected
from shiftme.full_backup import export_library,inspect_library,import_library
from shiftme.snapshots import create_generation,inventory

class DerivedRepairTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name); self.root=self.base/"profile"
        self.images={p:scene(p,32,18) for p in PHASES}
        self.ident=create_theme(self.root,"Original",self.images)
        self.folder=self.root/"themes"/self.ident
        self.state=Settings(theme=self.ident,automatic=True,display_mode="fill")
        save_settings(self.root,self.state)
    def damage(self):
        (self.folder/"day.bmp").write_bytes(b"broken")
        (self.folder/"night.bmp").unlink()
    def test_exact_repair_preserves_id_originals_and_evidence(self):
        self.damage()
        plan=inspect_repair(self.root,self.ident)
        self.assertEqual(len(plan.damaged),2)
        count,state=repair_derived(self.root,plan,self.state)
        self.assertEqual(count,2); self.assertFalse(state.automatic)
        self.assertEqual(state.theme,self.ident)
        self.assertEqual(state.schedule,self.state.schedule)
        self.assertEqual(load_settings(self.root),state)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)
        self.assertEqual(library_health(self.root)[1],[])
        evidence=list((self.root/"recovery"/"derived"/self.ident).iterdir())
        self.assertEqual([p.read_bytes() for p in evidence],[b"broken"])
        self.assertEqual(inspect_repair(self.root,self.ident).damaged,())
    def test_stale_plan_and_corrupt_original_refused(self):
        self.damage()
        plan=inspect_repair(self.root,self.ident)
        (self.folder/"day.bmp").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"cambió"):
            repair_derived(self.root,plan,self.state)
        self.assertEqual(load_settings(self.root),self.state)
        self.assertFalse((self.root/"recovery").exists())
        (self.folder/"day.original").write_bytes(b"bad")
        with self.assertRaises(ValueError): inspect_repair(self.root,self.ident)
        self.assertEqual((self.folder/"day.bmp").read_bytes(),b"changed")
    def test_interrupted_repair_preserves_evidence_and_pauses(self):
        from shiftme.derived_repair import atomic_bytes
        self.damage()
        plan=inspect_repair(self.root,self.ident)
        def write(path,data):
            if Path(path).name=="night.bmp": raise OSError("disk full")
            return atomic_bytes(path,data)
        with patch("shiftme.derived_repair.atomic_bytes",side_effect=write):
            with self.assertRaises(OSError): repair_derived(self.root,plan,self.state)
        state=load_settings(self.root)
        self.assertFalse(state.automatic)
        self.assertEqual((self.folder/"day.bmp").read_bytes(),self.images["day"])
        self.assertFalse((self.folder/"night.bmp").exists())
        self.assertEqual(repair_derived(self.root,inspect_repair(self.root,self.ident),state)[0],1)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)
    def test_backups_survive_derived_corruption_and_restore(self):
        self.damage()
        one=self.base/"one.shiftme"; all_=self.base/"all.shiftmelibrary"
        export_selected(self.root,self.state,one)
        export_library(self.root,self.state,all_)
        self.assertEqual(inspect_selected(one)[1],"Original")
        self.assertEqual(inspect_library(all_)[1],("Original",))
        self.assertEqual(create_generation(self.root),(2,0))
        self.assertEqual(len(inventory(self.root)[0]),2)
        a=self.base/"a"; b=self.base/"b"
        restored=import_selected(a,one,Settings())
        full,count=import_library(b,all_,Settings())
        self.assertEqual(count,1)
        for root,state in ((a,restored),(b,full)):
            self.assertFalse(state.automatic)
            self.assertEqual(originals(root,state.theme)[1],self.images)
        self.assertEqual((self.folder/"day.bmp").read_bytes(),b"broken")
    def test_missing_modern_manifest_never_downgrades_to_legacy(self):
        (self.folder/"manifest.json").unlink()
        with self.assertRaisesRegex(ValueError,"manifest"):
            durable_originals(self.root,self.ident)
        self.assertFalse((self.base/"one.shiftme").exists())
        with self.assertRaises(ValueError):
            export_selected(self.root,self.state,self.base/"one.shiftme")
        self.assertFalse((self.base/"one.shiftme").exists())
    def test_inactive_repair_does_not_change_active_automation(self):
        inactive=create_theme(self.root,"Inactive",self.images)
        (self.root/"themes"/inactive/"day.bmp").write_bytes(b"bad")
        plan=inspect_repair(self.root,inactive)
        self.assertEqual(repair_derived(self.root,plan,self.state),(1,self.state))
        self.assertEqual(load_settings(self.root),self.state)

    def test_startup_repair_preserves_current_settings_not_older_snapshot(self):
        from shiftme.__main__ import recover_ui
        self.damage()
        with patch("shiftme.__main__.messagebox.askyesno",return_value=True) as consent:
            self.assertTrue(recover_ui(None,self.root))
        self.assertEqual(consent.call_args.args[0],"Reparación de ShiftMe")
        self.assertEqual(load_settings(self.root).theme,self.ident)
        self.assertEqual(load_settings(self.root).display_mode,"fill")
        self.assertFalse(load_settings(self.root).automatic)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)
