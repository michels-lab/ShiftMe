from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic,sleep
import unittest
from shiftme.native_update_discovery import NativeUpdateDiscovery
from shiftme.updates import Release,auto_enabled,set_auto

class NativeUpdateDiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def finished(self,worker):
        until=monotonic()+3
        while worker.status()["busy"] and monotonic()<until:sleep(.01)
        self.assertFalse(worker.status()["busy"])
        return worker.status()

    def test_default_is_off_and_manual_check_does_not_block(self):
        entered=Event();release=Event();calls=[]
        def check():
            calls.append(1);entered.set();release.wait(2)
            return Release("available","0.3.0")
        worker=NativeUpdateDiscovery(self.root,checker=check)
        self.assertEqual(worker.initialize()["release"]["state"],"idle")
        self.assertFalse(auto_enabled(self.root))
        try:
            self.assertTrue(worker.start()["busy"])
            self.assertTrue(entered.wait(1))
            self.assertTrue(worker.start()["busy"])
            self.assertEqual(len(calls),1)
        finally:release.set()
        result=self.finished(worker)
        self.assertEqual(result["release"]["latest"],"0.3.0")
        self.assertFalse(result["install_enabled"])
        self.assertFalse(auto_enabled(self.root))

    def test_existing_consent_is_reused_and_revocation_persists(self):
        set_auto(self.root,True)
        worker=NativeUpdateDiscovery(self.root,checker=lambda:Release("current","0.2.6"))
        worker.initialize()
        self.assertEqual(self.finished(worker)["release"]["state"],"current")
        worker.consent(False)
        self.assertFalse(auto_enabled(self.root))
        self.assertEqual(worker.initialize()["release"]["state"],"current")
        with self.assertRaises(ValueError):worker.consent(1)

    def test_failure_is_terminal_without_installer_authority(self):
        def fail():raise OSError("offline")
        worker=NativeUpdateDiscovery(self.root,checker=fail)
        worker.start()
        result=self.finished(worker)
        self.assertEqual(result["release"]["state"],"error")
        self.assertFalse(result["install_enabled"])
