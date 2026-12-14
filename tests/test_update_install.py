import hashlib
from contextlib import nullcontext
from pathlib import Path
import tempfile
import unittest
from shiftme.art import scene
from shiftme.core import PHASES, Settings, save_settings
from shiftme.library import create_theme
from shiftme.update_install import prepare, handoff, discard, eligible
from shiftme.locking import exclusive, BusyError
from shiftme.updates import Release, RELEASES

PIN="a"*64
RAW=b"synthetic setup bytes"
def candidate():
    return Release("available","0.3.0",RELEASES+"/tag/v0.3.0","ShiftMe-Setup.exe",hashlib.sha256(RAW).hexdigest(),len(RAW))

class UpdateInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        self.root=self.folder/"profile"; self.root.mkdir()
        self.source=self.folder/"ShiftMe-Setup.exe"; self.source.write_bytes(RAW)
        self.backup=self.folder/"before.shiftmelibrary"
        self.ident=create_theme(self.root,"Fixture",{p:scene(p,32,18) for p in PHASES})
        self.settings=Settings(theme=self.ident,automatic=False)
        save_settings(self.root,self.settings)
        self.release=candidate()
    def prepare(self):
        return prepare(self.root,self.release,self.source,self.backup,signer_pin=PIN,signature=lambda _:PIN,identity=lambda _:("ShiftMe","0.3.0.0"))
    def launch(self,prepared,launch):
        return handoff(self.root,prepared,signer_pin=PIN,signature=lambda _:PIN,identity=lambda _:("ShiftMe","0.3.0.0"),protect=lambda _:nullcontext(),launch=launch)
    def test_no_signer_no_side_effect(self):
        with self.assertRaises(ValueError):
            prepare(self.root,self.release,self.source,self.backup)
        self.assertFalse(self.backup.exists())
        self.assertFalse((self.root/"update-staging").exists())
    def test_exact_copy_backup_and_interactive_handoff(self):
        p=self.prepare()
        self.assertEqual(p.installer.read_bytes(),RAW)
        self.assertTrue(self.backup.is_file())
        self.source.write_bytes(b"changed external file")
        launches=[]
        root=self.root
        class Process:
            def wait(self):
                with self_test.assertRaises(BusyError):
                    with exclusive(root/"app.lock"):
                        pass
                return 0
        self_test=self
        self.assertEqual(self.launch(p,lambda *a,**k:launches.append((a,k)) or Process()),0)
        with exclusive(root/"app.lock"):
            pass
        self.assertEqual(launches,[(([str(p.installer)],),{"cwd":str(p.installer.parent),"shell":False})])
        discard(self.root,p)
        self.assertFalse(p.installer.exists())
        self.assertTrue(self.backup.exists())
    def test_nonzero_setup_result_is_not_success_and_lock_released(self):
        p=self.prepare()
        class Process:
            def wait(self):
                return 2
        self.assertEqual(self.launch(p,lambda *a,**k:Process()),2)
        with exclusive(self.root/"app.lock"):
            pass
        self.assertTrue(self.backup.is_file())
        self.assertTrue(p.installer.is_file())

    def test_launch_failure_preserves_backup_and_releases_lock(self):
        p=self.prepare()
        def fail(*a,**k):
            raise OSError("fixture launch failure")
        with self.assertRaises(OSError):
            self.launch(p,fail)
        with exclusive(self.root/"app.lock"):
            pass
        self.assertTrue(self.backup.is_file())
        self.assertTrue(p.installer.is_file())

    def test_refuse_changed_profile_or_backup_or_staged_file(self):
        p=self.prepare()
        def forbidden(*a,**k): self.fail("Unsafe candidate launched")
        save_settings(self.root,Settings(theme=self.ident,automatic=True))
        with self.assertRaises(ValueError): self.launch(p,forbidden)
        save_settings(self.root,self.settings)
        original=self.backup.read_bytes()
        self.backup.write_bytes(original+b"tamper")
        with self.assertRaises((ValueError,OSError)): self.launch(p,forbidden)
        self.backup.write_bytes(original)
        p.installer.write_bytes(b"x"*len(RAW))
        with self.assertRaises(ValueError): self.launch(p,forbidden)
    def test_wrong_signature_no_backup_no_candidate(self):
        with self.assertRaises(ValueError):
            prepare(self.root,self.release,self.source,self.backup,signer_pin=PIN,signature=lambda _:"b"*64,identity=lambda _:("ShiftMe","0.3.0.0"))
        self.assertFalse(self.backup.exists())
        self.assertEqual(list((self.root/"update-staging").iterdir()),[])
    def test_cancel_cleanup_and_no_overwrite(self):
        def cancel(*a): raise ValueError("cancel fixture")
        with self.assertRaises(ValueError):
            prepare(self.root,self.release,self.source,self.backup,signer_pin=PIN,signature=lambda _:PIN,identity=lambda _:("ShiftMe","0.3.0.0"),progress=cancel)
        self.assertFalse(self.backup.exists())
        self.backup.write_bytes(b"keep")
        with self.assertRaises(FileExistsError): self.prepare()
        self.assertEqual(self.backup.read_bytes(),b"keep")
    def test_downgrade_and_foreign_origin_refused(self):
        from dataclasses import replace
        for release in (replace(self.release,latest="0.1.0"),replace(self.release,page="https://example.com"),replace(self.release,asset_name="../bad.exe")):
            with self.assertRaises(ValueError): eligible(release,PIN)

    def test_verified_archive_must_match_exact_source_content(self):
        from unittest.mock import patch
        from shiftme.full_backup import export_library
        def substituted(root,expected,dest,**kwargs):
            other=self.folder/"other"; other.mkdir()
            # Same settings and theme identity, different actual image bytes.
            import shutil
            shutil.copytree(root/"themes",other/"themes")
            save_settings(other,expected)
            from shiftme.library import manifest
            import json
            from shiftme.core import atomic_bytes
            from shiftme.library import normalize,digest
            folder=other/"themes"/self.ident
            data=scene("night",64,32)
            bmp=normalize(data)
            row=json.loads((folder/"manifest.json").read_text())
            row["images"]["dawn"]={"original_sha256":digest(data),"bmp_sha256":digest(bmp)}
            atomic_bytes(folder/"dawn.original",data)
            atomic_bytes(folder/"dawn.bmp",bmp)
            atomic_bytes(folder/"manifest.json",json.dumps(row).encode())
            manifest(folder)
            export_library(other,expected,dest,**kwargs)
        with patch("shiftme.update_install.export_library",side_effect=substituted):
            with self.assertRaisesRegex(ValueError,"Profile changed"):
                self.prepare()
        self.assertTrue(self.backup.is_file())
        self.assertEqual(list((self.root/"update-staging").iterdir()),[])
