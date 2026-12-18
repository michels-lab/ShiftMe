import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from shiftme.install_lifecycle import remove_owned_startup,installer_presence,APP_MUTEX,SETUP_MUTEX,setup_active,SetupBusyError
from shiftme.locking import exclusive
from shiftme.startup import Startup
from tools.build_windows_setup import license_digest,bundle_manifest,APPROVAL

class SetupSourceTests(unittest.TestCase):
    def test_license_fails_closed_and_receipt_is_byte_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); receipt=root/APPROVAL
            receipt.parent.mkdir(parents=True)
            with self.assertRaises(ValueError): license_digest(root)
            # Synthetic test-only content, not a license grant.
            texts={}
            for lang in ("es","en"):
                header="ShiftMe — "+("Acuerdo de licencia de usuario final" if lang=="es" else "End User License Agreement")
                version="Versión 2.0" if lang=="es" else "Version 2.0"
                text=header+"\n"+version+"\nCopyright © 2026 Michel Armando Duarte Flores\n"
                text+="".join(f"{n}. SYNTHETIC SECTION\n"+"test fixture only "*12+"\n" for n in range(1,18))
                texts[lang]=text.encode("utf-8")
                (root/("LICENSE."+lang+".txt")).write_bytes(texts[lang])
            full=texts["es"]+b"\n----------------------------------------\n\n"+texts["en"]
            (root/"LICENSE.txt").write_bytes(full)
            with self.assertRaises(ValueError): license_digest(root)
            sha=lambda data:hashlib.sha256(data).hexdigest()
            approval={"schema":2,"product":"ShiftMe","repository":"michels-lab/ShiftMe","profile":"personal-use",
                      "version":"2.0","template_commit":"a"*40,"license_sha256":sha(full),
                      "localized_sha256":{k:sha(v) for k,v in texts.items()},"owner_approval_reference":"SYNTHETIC TEST ONLY"}
            receipt.write_text(json.dumps(approval))
            self.assertEqual(license_digest(root),approval["license_sha256"])
            for name in ("LICENSE.txt","LICENSE.es.txt","LICENSE.en.txt"):
                path=root/name; before=path.read_bytes()
                path.write_bytes(before+b"changed")
                with self.assertRaises(ValueError): license_digest(root)
                path.write_bytes(before)
            for key,value in (("product","Other"),("profile","controlled"),("owner_approval_reference","pending"),("schema",1),("version","3.0")):
                receipt.write_text(json.dumps({**approval,key:value}))
                with self.assertRaises(ValueError): license_digest(root)
            receipt.write_text(json.dumps(approval))
            (root/"LICENSE.es.txt").unlink()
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
                      "AppMutex="+APP_MUTEX,"SetupMutex="+SETUP_MUTEX,"CheckForMutexes('"+APP_MUTEX+"')","Flags: unchecked","Tasks: desktopicon",
                      "--remove-owned-startup","Overlaps("):
            self.assertIn(token,script)
        self.assertIn(r'Name: "english"; MessagesFile: "compiler:Default.isl"; LicenseFile: "..\..\LICENSE.en.txt"',script)
        self.assertIn(r'Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"; LicenseFile: "..\..\LICENSE.es.txt"',script)
        self.assertNotIn("[UninstallDelete]",script)
        self.assertNotIn("[Registry]",script)
        self.assertNotIn("[InstallDelete]",script)
        self.assertNotRegex(script,r"(?i)TaskbarPinning[.]txt|(?:Pin)?TaskbarHelp|notepad[.]exe|Show how to pin|Ver cómo anclar|RequestPinCurrentAppAsync|taskbarpin|User Pinned")
        self.assertFalse((root/"packaging/windows/TaskbarPinning.txt").exists())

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

    def test_bilingual_interactive_gate_exercises_both_shortcut_choices(self):
        root=Path(__file__).resolve().parents[1]
        source=(root/"tools/windows_setup_wizard.py").read_text()
        self.assertIn('(("english",False),("spanish",True))',source)
        self.assertIn("checked_link(desktop,exe)",source)
        self.assertIn("Unchecked desktop task created a shortcut",source)
        self.assertIn("checked_link(programs,exe)",source)
        self.assertIn("installed_shot=launch(exe,env,out",source)
        self.assertIn("Taskbar instructions unexpectedly opened",source)
        self.assertIn("Unexpected final-page checklist action",source)
        self.assertIn("Fresh setup installed obsolete taskbar guide",source)
        self.assertIn("not exe.exists() and not desktop.exists() and not programs.exists()",source)


    @unittest.skipUnless(os.name=="nt" and os.environ.get("GITHUB_ACTIONS")=="true"
        and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted Windows only")
    def test_native_setup_guard_refuses_app_presence_and_releases(self):
        import ctypes as c
        from ctypes import wintypes as w
        from tools.windows_packaged_startup import mutex_present
        kernel=c.WinDLL("kernel32",use_last_error=True)
        create=kernel.CreateMutexW
        create.argtypes=(c.c_void_p,w.BOOL,w.LPCWSTR); create.restype=w.HANDLE
        close=kernel.CloseHandle
        close.argtypes=(w.HANDLE,); close.restype=w.BOOL
        self.assertFalse(setup_active())
        handle=create(None,False,SETUP_MUTEX)
        self.assertTrue(handle)
        try:
            self.assertTrue(setup_active())
            with self.assertRaises(SetupBusyError):
                with installer_presence():
                    self.fail("App entered Setup-owned session")
            self.assertFalse(mutex_present())
        finally:
            close(handle)
        self.assertFalse(setup_active())
        with installer_presence():
            self.assertTrue(mutex_present())
        self.assertFalse(mutex_present())
