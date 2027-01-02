"""Reject hidden central-directory allocation before touching a user profile."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import struct
import zipfile

from shiftme.archive_envelope import open_bounded_zip, preflight_zip, _MetadataReader, MAX_DIRECTORY
from shiftme.collection_transport import inspect_selection
from shiftme.core import Settings, PHASES, save_settings
from shiftme.recovery import verify_bundle, export_selected
from shiftme.full_backup import inspect_library, export_library, stage_library
from shiftme.library import create_theme
from shiftme.art import scene


def zip_bytes(count):
    buffer=BytesIO()
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED) as archive:
        for index in range(count):
            archive.writestr(f"{index}.shiftme",b"fixture")
    return buffer.getvalue()


def forged_count(raw,claimed):
    raw=bytearray(raw)
    footer=raw.rfind(b"PK\x05\x06")
    struct.pack_into("<2H",raw,footer+8,claimed,claimed)
    return raw


class EnvelopeBoundary(TestCase):
    def test_actual_directory_count_is_checked_before_zipfile_allocation(self):
        raw=forged_count(zip_bytes(20),1)
        # EOCD lies about the count; stdlib allocates all 20 entries.
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            self.assertEqual(len(archive.infolist()),20)
        with patch("shiftme.archive_envelope.zipfile.ZipFile",side_effect=AssertionError("allocation")):
            with self.assertRaisesRegex(ValueError,"directorio"):
                with open_bounded_zip(BytesIO(raw),7):
                    self.fail("invalid archive opened")

    def test_metadata_reader_cannot_allocate_large_directory_after_preflight(self):
        reader=_MetadataReader(BytesIO(b"x"*(MAX_DIRECTORY+64)))
        with self.assertRaises(ValueError): reader.read(MAX_DIRECTORY+1)
        with self.assertRaises(ValueError): reader.read()
        reader.handle.seek(0)
        reader.metadata_only=False
        self.assertEqual(len(reader.read()),MAX_DIRECTORY+64)

    def test_all_public_portable_entrypoints_reject_before_zipfile(self):
        raw=forged_count(zip_bytes(70),1)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            profile=root/"profile"
            profile.mkdir()
            for ext,inspect in ((".shiftme",verify_bundle),(".zip",lambda p:inspect_selection((p,))),
                                (".shiftmelibrary",inspect_library)):
                path=root/("forged"+ext)
                path.write_bytes(raw)
                with self.subTest(ext=ext),patch("shiftme.archive_envelope.zipfile.ZipFile",side_effect=AssertionError("allocation")):
                    with self.assertRaisesRegex(ValueError,"directorio"):
                        inspect(path)
            with patch("shiftme.archive_envelope.zipfile.ZipFile",side_effect=AssertionError("allocation")):
                with self.assertRaises(ValueError):
                    with stage_library(profile,root/"forged.shiftmelibrary"):
                        self.fail("invalid archive staged")
            self.assertEqual(list(profile.iterdir()),[])

    def test_real_native_pack_and_full_backup_roundtrip(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            root=base/"profile"
            original={phase:scene(phase,24,16) for phase in PHASES}
            ident=create_theme(root,"Fixture",original)
            settings=Settings(theme=ident)
            save_settings(root,settings)
            pack=base/"one.shiftme"
            export_selected(root,settings,pack)
            self.assertEqual(verify_bundle(pack),(settings,"Fixture",original))
            library=base/"full.shiftmelibrary"
            export_library(root,settings,library)
            self.assertEqual(inspect_library(library),(settings,("Fixture",)))
            lot=base/"lot.zip"
            with zipfile.ZipFile(lot,"w",compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("one.shiftme",pack.read_bytes())
            self.assertEqual(inspect_selection((lot,)).previews[0].name,"Fixture")
