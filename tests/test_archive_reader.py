"""One strict portable archive envelope and cancellable bounded payload reader."""
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from shiftme.archive_reader import strict_json,read_entry,exact_digest
from shiftme.archive_preview import PreviewCancelled
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings
from shiftme.library import create_theme
from shiftme.recovery import export_selected,inspect_selected,import_selected
from shiftme.full_backup import export_library,inspect_library

class ArchiveReader(unittest.TestCase):
    def fixture(self,root):
        profile=root/"profile"
        ident=create_theme(profile,"Six",{p:scene(p,64,36) for p in PHASES})
        state=Settings(theme=ident,automatic=True)
        save_settings(profile,state)
        selected=root/"one.shiftme"; library=root/"all.shiftmelibrary"
        export_selected(profile,state,selected)
        export_library(profile,state,library)
        return profile,state,selected,library

    def test_duplicate_json_keys_and_constants_rejected_at_any_depth(self):
        for raw in (b'{"schema":1,"schema":2}',b'{"settings":{"automatic":false,"automatic":true}}',
                    b'{"bad":NaN}',b'{"bad":Infinity}'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                strict_json(raw)

    def test_both_portable_formats_reject_ambiguous_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); profile,state,selected,library=self.fixture(root)
            before=(profile/"settings.json").read_bytes()
            for source,inspect in ((selected,inspect_selected),(library,inspect_library)):
                altered=root/("bad-"+source.name)
                with zipfile.ZipFile(source) as old,zipfile.ZipFile(altered,"w") as new:
                    for info in old.infolist():
                        data=old.read(info)
                        if info.filename=="manifest.json":
                            data=data.replace(b'{',b'{"schema":2,',1)
                        new.writestr(info.filename,data)
                with self.assertRaisesRegex(ValueError,"Duplicate archive metadata"):
                    inspect(altered)
            self.assertEqual((profile/"settings.json").read_bytes(),before)

    def test_selected_preview_cancels_during_hash_or_image_and_retains_no_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); profile,state,selected,_=self.fixture(root)
            before={p:p.read_bytes() for p in profile.rglob("*") if p.is_file()}
            for stop in ("Comprobando archivo","Leyendo "+PHASES[0],"Verificando que el archivo no cambió"):
                events=[]
                def progress(label,done,total):
                    events.append(label)
                    if label==stop: raise PreviewCancelled("fixture")
                with self.assertRaises(PreviewCancelled):
                    inspect_selected(selected,progress=progress)
                self.assertIn(stop,events)
            from shiftme.recovery import _read_exact
            self.assertEqual(_read_exact(selected,retain_images=False)[2],{})
            self.assertEqual({p:p.read_bytes() for p in profile.rglob("*") if p.is_file()},before)

    def test_exact_entry_checks_chunk_bounds_digest_and_cancellation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"fixture.zip"; raw=b"x"*(2*1024*1024+17)
            with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("entry",raw)
            with zipfile.ZipFile(path) as z:
                calls=[]
                self.assertEqual(read_entry(z,"entry",len(raw),expected=hashlib.sha256(raw).hexdigest(),
                    checkpoint=lambda d,t:calls.append((d,t))),raw)
                self.assertEqual(calls[-1],(len(raw),len(raw)))
                self.assertGreaterEqual(len(calls),4)
                with self.assertRaises(ValueError): read_entry(z,"entry",len(raw)-1)
                with self.assertRaisesRegex(ValueError,"digest mismatch"):
                    read_entry(z,"entry",len(raw),expected="0"*64)
                def cancel(d,t):
                    if d>=1024*1024: raise PreviewCancelled()
                with self.assertRaises(PreviewCancelled):
                    read_entry(z,"entry",len(raw),checkpoint=cancel)

    def test_changed_confirmed_archive_cannot_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); profile,state,selected,_=self.fixture(root)
            receipt=inspect_selected(selected)[2]
            with selected.open("ab") as stream: stream.write(b"changed")
            before=(profile/"settings.json").read_bytes()
            with self.assertRaisesRegex(ValueError,"cambió"):
                import_selected(profile,selected,state,expected_digest=receipt)
            self.assertEqual((profile/"settings.json").read_bytes(),before)
