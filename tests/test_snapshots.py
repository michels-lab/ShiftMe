import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shiftme.core import PHASES,Settings,save_settings,load_settings
from shiftme.art import scene
from shiftme.library import create_theme,originals,list_themes
from shiftme.snapshots import create_generation,inventory,recovery_options,restore_generation
from shiftme.recovery import receipt

class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"profile"
        self.images={p:scene(p,16,16) for p in PHASES}
        self.ident=create_theme(self.root,"Original",self.images)
        self.settings=Settings(theme=self.ident,automatic=True)
        save_settings(self.root,self.settings)

    def test_rotation_and_deduplication(self):
        self.assertEqual(create_generation(self.root),(2,0))
        self.assertEqual(len(inventory(self.root)[0]),2)
        before=[g.sha256 for g in inventory(self.root)[0]]
        with patch("shiftme.snapshots.write_verified_library",side_effect=AssertionError("unchanged data must not write an archive")):
            self.assertEqual(create_generation(self.root),(2,0))
        self.assertEqual([g.sha256 for g in inventory(self.root)[0]],before)
        save_settings(self.root,Settings())
        self.assertEqual(create_generation(self.root),(2,0))
        valid,_=inventory(self.root)
        self.assertEqual(len(valid),2)
        self.assertEqual(valid[0].settings,Settings())
        self.assertEqual(valid[1].settings,self.settings)
        self.assertEqual(valid[0].count,1)

    def test_failed_second_seed_preserves_first_and_retry_completes(self):
        with patch("shiftme.snapshots.seed_copy",side_effect=OSError("second archive disk full")):
            with self.assertRaisesRegex(OSError,"second archive"):
                create_generation(self.root)
        valid,damaged=inventory(self.root)
        self.assertEqual((len(valid),len(damaged)),(1,0))
        first=valid[0]
        with patch("shiftme.snapshots.write_verified_library",side_effect=AssertionError("seed must not re-encode source")):
            self.assertEqual(create_generation(self.root),(2,0))
        copies=inventory(self.root)[0]
        self.assertEqual({g.sha256 for g in copies},{first.sha256})
        self.assertEqual(len({g.path for g in copies}),2)
        self.assertEqual(load_settings(self.root),self.settings)

    def test_bad_source_or_disk_failure_keeps_previous_generations(self):
        create_generation(self.root); create_generation(self.root)
        before={g.path:g.sha256 for g in inventory(self.root)[0]}
        save_settings(self.root,Settings())
        with patch("shiftme.snapshots.write_verified_library",side_effect=OSError("disk full")):
            with self.assertRaises(OSError): create_generation(self.root)
        (self.root/"themes"/self.ident/"day.original").write_bytes(b"damaged")
        with self.assertRaises(ValueError): create_generation(self.root)
        self.assertEqual({g.path:g.sha256 for g in inventory(self.root)[0]},before)

    def test_corrupt_generation_preserved_and_survivor_restored(self):
        create_generation(self.root)
        save_settings(self.root,Settings())
        create_generation(self.root)
        valid,_=inventory(self.root)
        damaged=valid[0].path
        damaged.write_bytes(b"broken archive")
        self.assertEqual(create_generation(self.root),(2,1))
        self.assertEqual(damaged.read_bytes(),b"broken archive")
        valid,_=inventory(self.root)
        item=next(g for g in valid if g.settings==self.settings)
        primary=self.root/"settings.json"
        primary.write_bytes(b"")
        restored,count=restore_generation(self.root,item,receipt(self.root))
        self.assertFalse(restored.automatic)
        self.assertEqual(count,1)
        self.assertNotEqual(restored.theme,self.ident)
        self.assertEqual(originals(self.root,restored.theme),("Original",self.images))
        self.assertTrue(any(p.read_bytes()==b"" for p in (self.root/"recovery").iterdir()))
        self.assertEqual(load_settings(self.root),restored)

    def test_confirmation_stale_and_healthy_primary_not_overwritten(self):
        create_generation(self.root)
        item,state=recovery_options(self.root)[0]
        with self.assertRaisesRegex(ValueError,"healthy"):
            restore_generation(self.root,item,state)
        (self.root/"settings.json").write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError,"changed"):
            restore_generation(self.root,item,state)
        item,state=recovery_options(self.root)[0]
        item.path.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"changed after preview"):
            restore_generation(self.root,item,state)
        self.assertEqual((self.root/"settings.json").read_bytes(),b"corrupt")
        self.assertEqual(len(list_themes(self.root)),2)

    def test_non_generation_files_not_pruned(self):
        create_generation(self.root); create_generation(self.root)
        unrelated=self.root/"snapshots"/"owner-notes.txt"
        unrelated.write_bytes(b"preserve")
        save_settings(self.root,Settings())
        create_generation(self.root)
        self.assertEqual(unrelated.read_bytes(),b"preserve")

    def test_recover_missing_active_theme_preserves_damaged_directory(self):
        create_generation(self.root)
        item,state=recovery_options(self.root)[0]
        damaged=self.root/"themes"/self.ident/"day.original"
        damaged.write_bytes(b"broken")
        restored,_=restore_generation(self.root,item,state)
        self.assertEqual(damaged.read_bytes(),b"broken")
        self.assertNotEqual(restored.theme,self.ident)
        self.assertFalse(restored.automatic)
        self.assertEqual(originals(self.root,restored.theme)[1],self.images)

    def test_generation_reuses_exact_live_collection_at_capacity(self):
        create_generation(self.root)
        item,_=recovery_options(self.root)[0]
        (self.root/"settings.json").write_bytes(b"corrupt")
        before=set((self.root/"themes").iterdir())
        with patch("shiftme.library.MAX_THEMES",1):
            restored,count=restore_generation(self.root,item,receipt(self.root))
        self.assertEqual(count,0)
        self.assertEqual(restored.theme,self.ident)
        self.assertFalse(restored.automatic)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)
        self.assertEqual(set((self.root/"themes").iterdir()),before)
        self.assertEqual(load_settings(self.root),restored)

    def test_generation_at_capacity_refuses_nonidentical_collection(self):
        create_generation(self.root)
        item,_=recovery_options(self.root)[0]
        (self.root/"settings.json").write_bytes(b"corrupt")
        (self.root/"themes"/self.ident/"day.original").write_bytes(b"damaged")
        before=set((self.root/"themes").iterdir())
        with patch("shiftme.library.MAX_THEMES",1):
            with self.assertRaisesRegex(ValueError,"límite de respaldo"):
                restore_generation(self.root,item,receipt(self.root))
        self.assertEqual((self.root/"settings.json").read_bytes(),b"corrupt")
        self.assertEqual(set((self.root/"themes").iterdir()),before)
        self.assertEqual((self.root/"themes"/self.ident/"day.original").read_bytes(),b"damaged")

    def test_unchanged_at_retention_limit_does_not_write(self):
        create_generation(self.root)
        before={g.path:g.sha256 for g in inventory(self.root)[0]}
        with patch("shiftme.snapshots.MAX_GENERATION_FILES",2), patch("shiftme.snapshots.write_verified_library",side_effect=AssertionError("unnecessary write")):
            self.assertEqual(create_generation(self.root),(2,0))
        self.assertEqual({g.path:g.sha256 for g in inventory(self.root)[0]},before)

    def test_new_collection_changes_identity_even_when_settings_do_not(self):
        create_generation(self.root)
        create_theme(self.root,"Second",self.images)
        self.assertEqual(create_generation(self.root),(2,0))
        valid,_=inventory(self.root)
        self.assertEqual([g.count for g in valid],[2,1])
        self.assertEqual(load_settings(self.root),self.settings)

    def test_no_write_path_validates_originals_not_only_manifest(self):
        create_generation(self.root)
        before={g.path:g.sha256 for g in inventory(self.root)[0]}
        (self.root/"themes"/self.ident/"day.original").write_bytes(b"bad")
        with patch("shiftme.snapshots.write_verified_library",side_effect=AssertionError("invalid source must not be written")):
            with self.assertRaisesRegex(ValueError,"Original integrity mismatch"):
                create_generation(self.root)
        self.assertEqual({g.path:g.sha256 for g in inventory(self.root)[0]},before)

    def test_retention_preflights_all_candidates_before_any_deletion(self):
        from shiftme.snapshots import _retain_two,inspect
        from shiftme.full_backup import _export_locked
        import shutil
        create_generation(self.root)
        valid,_=inventory(self.root)
        folder=self.root/"snapshots"
        older=folder/"extra-old"
        oldest=folder/"extra-oldest"
        shutil.copyfile(valid[-1].path,older)
        shutil.copyfile(valid[-1].path,oldest)
        plan=valid+[inspect(older),inspect(oldest)]
        oldest.write_bytes(b"damaged")
        with self.assertRaises(Exception):
            _retain_two(plan)
        self.assertTrue(older.exists())
        self.assertEqual(oldest.read_bytes(),b"damaged")

    def test_profile_writer_not_blocked_and_stale_capture_never_published(self):
        from threading import Event,Thread
        from shiftme.full_backup import write_verified_library
        from shiftme.locking import exclusive,BusyError
        create_generation(self.root)
        before={g.path:g.sha256 for g in inventory(self.root)[0]}
        save_settings(self.root,Settings())
        entered=Event(); release=Event(); errors=[]
        def write(*args,**kwargs):
            entered.set()
            if not release.wait(5): raise RuntimeError("profile write was blocked")
            return write_verified_library(*args,**kwargs)
        def run():
            try: create_generation(self.root)
            except Exception as exc: errors.append(exc)
        with patch("shiftme.snapshots.write_verified_library",side_effect=write):
            worker=Thread(target=run)
            worker.start()
            try:
                self.assertTrue(entered.wait(5))
                # Only generation writers are excluded during archive I/O.
                with self.assertRaises(BusyError):
                    with exclusive(self.root/"snapshots.lock"): pass
                save_settings(self.root,self.settings,expected=Settings())
            finally:
                release.set()
                worker.join(10)
            self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors),1)
        self.assertIn("perfil cambió",str(errors[0]))
        self.assertEqual({g.path:g.sha256 for g in inventory(self.root)[0]},before)
        self.assertFalse(list((self.root/"snapshots").glob(".generation-stage-*")))

    def test_new_collection_during_private_staging_rejects_capture(self):
        from shiftme.full_backup import write_verified_library
        create_generation(self.root)
        before={g.path:g.sha256 for g in inventory(self.root)[0]}
        save_settings(self.root,Settings())
        def write(root,settings,dest,**kwargs):
            write_verified_library(root,settings,dest,**kwargs)
            create_theme(root,"Late addition",self.images)
        with patch("shiftme.snapshots.write_verified_library",side_effect=write):
            with self.assertRaisesRegex(ValueError,"perfil cambió"):
                create_generation(self.root)
        self.assertEqual({g.path:g.sha256 for g in inventory(self.root)[0]},before)
        self.assertEqual(len(list_themes(self.root)),3)

    def test_retention_does_not_redecode_verified_archives(self):
        from shiftme.snapshots import _retain_two
        create_generation(self.root)
        valid,_=inventory(self.root)
        with patch("shiftme.snapshots.inspect",side_effect=AssertionError("redundant ZIP verification")):
            _retain_two(valid)
        self.assertEqual(len(inventory(self.root)[0]),2)
