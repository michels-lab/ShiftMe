import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import Settings,PHASES,save_settings,load_settings
from shiftme.library import create_theme,originals
from shiftme.snapshots import create_generation,inventory
from shiftme.recovery import receipt
from shiftme.derived_repair import inspect_repair,repair_derived
from shiftme.archive_preview import PreviewCancelled
from shiftme.__main__ import startup_profile,startup_backup,recover_ui,startup_job

class StartupRecovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"profile"
        self.root.mkdir()
        self.images={p:scene(p,16,16) for p in PHASES}

    def fingerprint(self):
        return {str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_fresh_profile_verification_is_read_only(self):
        self.assertEqual(startup_profile(self.root),Settings())
        self.assertEqual(inventory(self.root),([],[]))
        self.assertEqual(list(self.root.iterdir()),[])
        self.assertIn("aún no",startup_backup(None,self.root))

    def test_library_only_default_profile_is_not_misclassified(self):
        create_theme(self.root,"Draft",self.images)
        create_generation(self.root)
        before=self.fingerprint()
        self.assertEqual(startup_profile(self.root),Settings())
        self.assertEqual(self.fingerprint(),before)

    def test_missing_primary_with_only_generations_requires_consent(self):
        ident=create_theme(self.root,"Original",self.images)
        save_settings(self.root,Settings(theme=ident,automatic=True))
        create_generation(self.root)
        (self.root/"settings.json").unlink()
        before=self.fingerprint()
        with self.assertRaisesRegex(ValueError,"Recuperación requerida"):
            startup_profile(self.root)
        with patch("shiftme.__main__.messagebox.askyesno",return_value=False):
            self.assertFalse(recover_ui(None,self.root))
        self.assertEqual(self.fingerprint(),before)
        with patch("shiftme.__main__.messagebox.askyesno",return_value=True):
            self.assertTrue(recover_ui(None,self.root))
        restored=startup_profile(self.root)
        self.assertFalse(restored.automatic)
        self.assertEqual(originals(self.root,restored.theme)[1],self.images)
        self.assertEqual(originals(self.root,ident)[1],self.images)

    def test_damaged_only_generation_blocks_default_startup(self):
        ident=create_theme(self.root,"Draft",self.images)
        create_generation(self.root)
        for generation in inventory(self.root)[0]:
            generation.path.write_bytes(b"damaged")
        before=self.fingerprint()
        with self.assertRaisesRegex(ValueError,"Recuperación requerida"):
            startup_profile(self.root)
        self.assertEqual(self.fingerprint(),before)

    def test_stale_settings_bytes_block_exact_startup_repair(self):
        ident=create_theme(self.root,"Original",self.images)
        current=Settings(theme=ident,automatic=True)
        save_settings(self.root,current)
        target=self.root/"themes"/ident/"day.bmp"
        target.write_bytes(b"broken")
        plan=inspect_repair(self.root,ident)
        state=receipt(self.root)
        primary=self.root/"settings.json"
        primary.write_bytes(primary.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"archivos de ajustes cambiaron"):
            repair_derived(self.root,plan,current,expected_receipt=state)
        self.assertEqual(target.read_bytes(),b"broken")
        self.assertTrue(load_settings(self.root).automatic)

    def test_cancelled_recovery_discovery_never_requests_consent(self):
        with patch("shiftme.__main__.startup_job",side_effect=PreviewCancelled("cancelled")), patch("shiftme.__main__.messagebox.askyesno") as consent:
            self.assertFalse(recover_ui(None,self.root))
        consent.assert_not_called()

    def test_failed_startup_backup_report_does_not_reset_settings(self):
        save_settings(self.root,Settings(automatic=True))
        before=self.fingerprint()
        with patch("shiftme.__main__.create_generation",side_effect=OSError("disk full")):
            self.assertIn("respaldo pendiente",startup_backup(None,self.root))
        self.assertEqual(self.fingerprint(),before)
