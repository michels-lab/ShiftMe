"""Legacy migration and interrupted multi-collection promotion on disposable profiles."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES,LEGACY_PHASES,Settings,Schedule,save_settings,load_settings
from shiftme.library import create_theme,originals,manifest,list_themes,theme_dir
from shiftme.full_backup import export_library,import_library,inspect_library
from shiftme.snapshots import create_generation,inventory

class RecoveryMigration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.images={p:scene(p,18,12) for p in PHASES}

    def test_legacy_four_bmp_collection_roundtrip_to_manifest(self):
        source=self.base/"legacy"
        legacy="1"*32
        folder=source/"themes"/legacy
        folder.mkdir(parents=True)
        historical={p:self.images[p] for p in LEGACY_PHASES}
        for phase,data in historical.items():
            (folder/(phase+".bmp")).write_bytes(data)
        self.assertEqual(manifest(folder)["schema"],0)
        settings=Settings(Schedule(("00:30","05:00","08:00","12:30","18:00","21:00")),legacy,True)
        save_settings(source,settings)
        self.assertEqual(create_generation(source),(2,0))
        verified=inventory(source)[0]
        self.assertTrue(all(g.count==1 and g.settings==settings for g in verified))
        dest=self.base/"portable.shiftmelibrary"
        export_library(source,settings,dest)
        self.assertEqual(inspect_library(dest)[1],("Tema "+legacy[:8],))
        target=self.base/"migrated"
        restored,count=import_library(target,dest,Settings())
        self.assertEqual(count,1)
        self.assertFalse(restored.automatic)
        self.assertEqual(restored.schedule,settings.schedule)
        self.assertEqual(manifest(theme_dir(target,restored.theme))["schema"],1)
        self.assertEqual(originals(target,restored.theme)[1],historical)
        self.assertEqual(originals(source,legacy)[1],historical)
        self.assertFalse((folder/"manifest.json").exists())

    def test_interrupted_second_promotion_does_not_replace_primary_or_existing_theme(self):
        source=self.base/"source"
        ident=create_theme(source,"First",self.images)
        create_theme(source,"Second",self.images)
        settings=Settings(theme=ident,automatic=True)
        save_settings(source,settings)
        dest=self.base/"portable.shiftmelibrary"
        export_library(source,settings,dest)
        target=self.base/"target"
        existing=create_theme(target,"Existing",self.images)
        current=Settings(theme=existing,automatic=False)
        save_settings(target,current)
        before=(target/"settings.json").read_bytes()
        actual_rename=os.rename
        calls=[]
        def interrupted(src,dst):
            calls.append(str(dst))
            if len(calls)==2:
                raise OSError("simulated interrupted promotion")
            return actual_rename(src,dst)
        with patch("shiftme.full_backup.os.rename",side_effect=interrupted):
            with self.assertRaisesRegex(OSError,"interrupted promotion"):
                import_library(target,dest,current)
        self.assertEqual((target/"settings.json").read_bytes(),before)
        self.assertEqual(load_settings(target),current)
        self.assertEqual(originals(target,existing),("Existing",self.images))
        # The first promoted collection is intact; never delete it or the preexisting data.
        custom=[t for t in list_themes(target) if t.id!="horizon"]
        self.assertEqual(len(custom),2)
        self.assertEqual(originals(target,next(t.id for t in custom if t.id!=existing))[1],self.images)
        self.assertFalse(any(p.name.startswith(".library-import-") for p in target.iterdir()))
        self.assertEqual(load_settings(source),settings)
