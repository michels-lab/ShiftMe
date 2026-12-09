import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from shiftme.install_lifecycle import remove_owned_startup,installer_presence,APP_MUTEX
from shiftme.locking import exclusive
from shiftme.startup import Startup
from tools.build_windows_setup import license_digest,bundle_manifest,APPROVAL

class SetupSourceTests(unittest.TestCase):
    def test_license_fails_closed_and_receipt_is_byte_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); receipt=root/APPROVAL
            receipt.parent.mkdir(parents=True)
            with self.assertRaises(ValueError): license_digest(root)
            # Synthetic in-memory test fixture; never the product license.
            fixture=b"ShiftMe COPYRIGHT synthetic test only. "+b"fixture "*50
            (root/"LICENSE.txt").write_bytes(fixture)
            with self.assertRaises(ValueError): license_digest(root)
            approval={"schema":1,"product":"ShiftMe","license_sha256":hashlib.sha256(fixture).hexdigest(),"owner_approval_reference":"TEST FIXTURE ONLY"}
            receipt.write_text(json.dumps(approval))
            self.assertEqual(license_digest(root),approval["license_sha256"])
            (root/"LICENSE.txt").write_bytes(fixture+b"changed")
            with self.assertRaises(ValueError): license_digest(root)
            (root/"LICENSE.txt").write_bytes(fixture)
            receipt.write_text(json.dumps({**approval,"product":"Other"}))
            with self.assertRaises(ValueError): license_digest(root)
            receipt.write_text(json.dumps({**approval,"owner_approval_reference":""}))
            with self.assertRaises(ValueError): license_digest(root)

    def test_bundle_identity_and_missing_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"ShiftMe.exe").write_bytes(b"fixture")
            with self.assertRaises(ValueError): bundle_manifest(root)
            (root/"_internal").mkdir()
            (root/"_internal"/"fixture.dll").write_bytes(b"fixture dependency")
            items=bundle_manifest(root)
            self.assertEqual({x["path"] for x in items},{"ShiftMe.exe","_internal/fixture.dll"})
            self.assertEqual(next(x["sha256"] for x in items if x["path"]=="ShiftMe.exe"),hashlib.sha256(b"fixture").hexdigest())

    def test_setup_consent_and_no_profile_deletion(self):
        root=Path(__file__).resolve().parents[1]
        script=(root/"packaging/windows/ShiftMe.iss").read_text()
        for token in ("DisableWelcomePage=no",r"LicenseFile=..\..\LICENSE.txt","PrivilegesRequired=lowest",
                      "AppMutex="+APP_MUTEX,"Flags: unchecked","Tasks: desktopicon",
                      "postinstall skipifsilent unchecked","--remove-owned-startup","Overlaps("):
            self.assertIn(token,script)
        self.assertNotIn("[UninstallDelete]",script)
        self.assertNotIn("[Registry]",script)
        self.assertNotIn("[InstallDelete]",script)
        guide=(root/"packaging/windows/TaskbarPinning.txt").read_text()
        for token in ("Pin to taskbar","Anclar a la barra de tareas","Right-click","clic derecho"):
            self.assertIn(token,guide)

    def test_uninstall_only_own_startup_and_busy_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); box={"value":"own"}
            def delete(): box.pop("value")
            s=Startup("own",lambda:box.get("value"),lambda value:box.update(value=value),delete)
            with installer_presence():
                with exclusive(root/"app.lock"):
                    with self.assertRaises(RuntimeError): remove_owned_startup(root,s)
            self.assertEqual(box["value"],"own")
            self.assertEqual(remove_owned_startup(root,s),"removed")
            self.assertEqual(remove_owned_startup(root,s),"absent")
            box["value"]="foreign"
            self.assertEqual(remove_owned_startup(root,s),"foreign-preserved")
            self.assertEqual(box["value"],"foreign")
            with self.assertRaises(RuntimeError): remove_owned_startup(root,None)
