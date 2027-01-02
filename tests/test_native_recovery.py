import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from shiftme.art import scene
from shiftme.core import PHASES,Settings,load_settings,save_settings
from shiftme.library import create_theme,originals
from shiftme.native_recovery import NativeRecovery
from shiftme.snapshots import create_generation
from shiftme.webview_bridge import admit_profile

class NativeRecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.images={p:scene(p,32,18) for p in PHASES}
        self.ident=create_theme(self.root,"Original",self.images)
        save_settings(self.root,Settings(theme=self.ident,automatic=True))

    def fingerprint(self):
        return {str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def missing_primary(self):
        create_generation(self.root)
        (self.root/"settings.json").unlink()

    def test_healthy_profile_cannot_be_recovered(self):
        before=self.fingerprint()
        with self.assertRaises(ValueError):NativeRecovery(self.root).inspect()
        self.assertEqual(self.fingerprint(),before)

    def test_cancelled_review_preserves_every_file(self):
        self.missing_primary()
        before=self.fingerprint()
        sink=BytesIO()
        self.assertFalse(admit_profile(self.root,BytesIO(b'{"op":"cancel"}\n'),sink))
        messages=[json.loads(x) for x in sink.getvalue().splitlines()]
        self.assertEqual([m["admission"] for m in messages],["reviewing","recovery","cancelled"])
        self.assertTrue(messages[1]["choices"])
        self.assertEqual(self.fingerprint(),before)

    def test_generation_confirmation_keeps_original_and_pauses(self):
        self.missing_primary()
        before=self.fingerprint()
        review=NativeRecovery(self.root)
        choices=review.inspect()
        self.assertEqual(self.fingerprint(),before)
        ident=next(row["id"] for row in choices if row["kind"]=="library")
        with self.assertRaises(ValueError):review.confirm(True)
        settings=review.confirm(ident)
        self.assertFalse(settings.automatic)
        self.assertEqual(load_settings(self.root),settings)
        self.assertEqual(originals(self.root,self.ident)[1],self.images)
        self.assertEqual(originals(self.root,settings.theme)[1],self.images)
        with self.assertRaises(ValueError):review.confirm(ident)

    def test_stale_receipt_rejects_confirm_without_mutation(self):
        self.missing_primary()
        review=NativeRecovery(self.root)
        choices=review.inspect()
        (self.root/"settings.json").write_bytes(b"changed after review")
        before=self.fingerprint()
        with self.assertRaises(ValueError):review.confirm(choices[0]["id"])
        self.assertEqual(self.fingerprint(),before)

    def test_derived_repair_requires_confirmation_and_preserves_evidence(self):
        target=self.root/"themes"/self.ident/"day.bmp"
        original=target.read_bytes()
        target.write_bytes(b"damaged")
        before=self.fingerprint()
        review=NativeRecovery(self.root)
        choices=review.inspect()
        self.assertEqual(self.fingerprint(),before)
        ident=next(row["id"] for row in choices if row["kind"]=="repair")
        repaired=review.confirm(ident)
        self.assertFalse(repaired.automatic)
        self.assertEqual(repaired.theme,self.ident)
        self.assertEqual(target.read_bytes(),original)
        self.assertTrue(any(p.read_bytes()==b"damaged" for p in (self.root/"recovery"/"derived").rglob("*.bmp")))
        self.assertEqual(originals(self.root,self.ident)[1],self.images)

if __name__=="__main__":unittest.main()
