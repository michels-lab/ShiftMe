import json
import os
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
import unittest

from shiftme.core import Settings, load_settings, save_settings
from shiftme.desktop_runtime import DesktopRuntime
from shiftme.runtime_session import RuntimeProfileSession
from shiftme.webview_bridge import Bridge, serve


class RuntimeSessionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        save_settings(self.root, Settings())
        self.wall = datetime(2027, 1, 2, 10)
        self.steady = 0
        self.writes = Queue()
        self.instances = []

    def factory(self, root, settings, operation=None):
        def apply(root, display, monitor, request, gate, *, wall):
            gate.begin()
            self.writes.put(request.phase)
        def runtime(*args, **kwargs):
            return DesktopRuntime(*args, **kwargs, wall=lambda: self.wall,
                                  steady=lambda: self.steady, operation=operation or apply)
        session = RuntimeProfileSession(root, settings, None, runtime_factory=runtime)
        self.instances.append(session)
        return session

    def test_startup_requires_explicit_native_capability_and_preserves_foreign_entry(self):
        from shiftme.startup import Startup
        value=[None]
        startup=Startup("owned",lambda:value[0],lambda v:value.__setitem__(0,v),
                        lambda:value.__setitem__(0,None))
        bridge=Bridge(self.root,session_factory=self.factory,startup=startup)
        self.assertEqual(bridge.dispatch({"id":1,"op":"state"})["startup"],"off")
        with self.assertRaises(ValueError):
            bridge.dispatch({"id":2,"op":"startup_set","enabled":1})
        self.assertIsNone(value[0])
        self.assertEqual(bridge.dispatch({"id":3,"op":"startup_set","enabled":True}),{"startup":"on"})
        self.assertEqual(value[0],"owned")
        self.assertEqual(bridge.dispatch({"id":4,"op":"startup_set","enabled":False}),{"startup":"off"})
        value[0]="foreign"
        with self.assertRaises(ValueError):
            bridge.dispatch({"id":5,"op":"startup_set","enabled":True})
        self.assertEqual(value[0],"foreign")
        self.assertEqual(bridge.dispatch({"id":6,"op":"state"})["startup"],"conflict")
        self.assertFalse(load_settings(self.root).automatic)
        bridge.session.close()

    def test_readonly_cannot_admit_runtime_actions(self):
        bridge = Bridge(self.root)
        bridge.dispatch({"id": 1, "op": "state"})
        for op in ("status", "pause", "resume"):
            with self.assertRaises(ValueError):
                bridge.dispatch({"id": 2, "op": op})
        self.assertFalse(load_settings(self.root).automatic)

    def test_state_reread_reuses_single_owner_and_profile_conflict_fails_closed(self):
        bridge = Bridge(self.root, session_factory=self.factory)
        bridge.dispatch({"id": 1, "op": "state"})
        bridge.dispatch({"id": 2, "op": "state"})
        self.assertEqual(len(self.instances), 1)
        bridge.dispatch({"id": 3, "op": "resume"})
        external = replace(load_settings(self.root), display_mode="fit")
        save_settings(self.root, external)
        bridge.session.tick()
        self.assertEqual(bridge.dispatch({"id": 4, "op": "status"})["state"], "profile-conflict")
        self.assertEqual(load_settings(self.root), external)
        with self.assertRaises(ValueError):
            bridge.dispatch({"id": 5, "op": "resume"})
        self.assertTrue(self.writes.empty())
        bridge.session.close()

    def test_pause_cancels_preparing_transaction_and_blocks_audition_until_settled(self):
        entered, release = Event(), Event()
        def operation(root, display, monitor, request, gate, *, wall):
            entered.set()
            if not release.wait(3):
                raise RuntimeError("fixture timeout")
            gate.begin()
            self.writes.put(request.phase)
        bridge = Bridge(self.root, session_factory=lambda r,s:self.factory(r,s,operation))
        bridge.dispatch({"id": 1, "op": "state"})
        bridge.dispatch({"id": 2, "op": "resume"})
        try:
            bridge.session.tick()
            self.assertTrue(entered.wait(2))
            result = bridge.dispatch({"id": 3, "op": "pause"})
            self.assertFalse(result["settings"]["automatic"])
            self.assertTrue(result["busy"])
            with self.assertRaises(ValueError):
                bridge.dispatch({"id": 4, "op": "audition", "theme": "horizon", "mode": "system", "phase": "night"})
        finally:
            release.set()
            bridge.session.close()
        self.assertTrue(self.writes.empty())
        self.assertFalse(load_settings(self.root).automatic)

    def test_native_notification_batch_reapplies_only_when_automatic(self):
        bridge=Bridge(self.root,session_factory=self.factory)
        bridge.dispatch({"id":1,"op":"state"})
        with self.assertRaises(ValueError):
            bridge.dispatch({"id":2,"op":"native_reconcile","events":["unknown"]})
        with self.assertRaises(ValueError):
            bridge.dispatch({"id":3,"op":"native_reconcile","events":["display-change","display-change"]})
        paused=bridge.dispatch({"id":4,"op":"native_reconcile","events":["display-change"]})
        self.assertEqual(paused["native_reconciliations"],0)
        bridge.dispatch({"id":5,"op":"resume"})
        def settle(count):
            deadline=monotonic()+3
            while monotonic()<deadline:
                bridge.session.tick()
                status=bridge.dispatch({"id":6,"op":"status"})
                if status["applications"]==count and not status["busy"]:return status
                sleep(.01)
            self.fail("Native application did not settle")
        self.assertEqual(settle(1)["applied_phase"],"day")
        self.assertEqual(self.writes.get(timeout=1),"day")
        result=bridge.dispatch({"id":7,"op":"native_reconcile","events":["display-change","system-resume","session-unlock"]})
        self.assertEqual(result["native_reconciliations"],1)
        self.assertEqual(settle(2)["applied_phase"],"day")
        self.assertEqual(self.writes.get(timeout=1),"day")
        bridge.dispatch({"id":8,"op":"pause"})
        bridge.dispatch({"id":9,"op":"native_reconcile","events":["session-unlock"]})
        bridge.session.tick()
        self.assertTrue(self.writes.empty())
        bridge.session.close()

    def test_idle_transport_applies_clock_transition_without_ui_and_drains_eof(self):
        req_read, req_write = os.pipe()
        res_read, res_write = os.pipe()
        requests = os.fdopen(req_write, "wb", buffering=0)
        replies = Queue()
        errors = Queue()
        def owner():
            try:
                with os.fdopen(req_read,"rb") as src, os.fdopen(res_write,"wb") as sink:
                    serve(self.root,src,sink,session_factory=self.factory,runtime=True,interval=.015)
            except Exception as exc:
                errors.put(exc)
        def reader():
            with os.fdopen(res_read,"rb") as source:
                for line in source:
                    replies.put(json.loads(line))
        thread = Thread(target=owner); thread.start()
        collector = Thread(target=reader); collector.start()
        def rpc(ident, op):
            requests.write(json.dumps({"id":ident,"op":op}).encode()+b"\n")
            result=replies.get(timeout=5)
            self.assertEqual(result["id"],ident)
            self.assertTrue(result["ok"])
            return result["data"]
        try:
            self.assertTrue(rpc(1,"state")["runtime"])
            self.assertTrue(rpc(2,"resume")["settings"]["automatic"])
            self.assertEqual(self.writes.get(timeout=3),"day")
            # No RPC, browser timer or UI wake-up drives this transition.
            self.wall += timedelta(hours=2); self.steady += 7200
            self.assertEqual(self.writes.get(timeout=3),"noon")
            deadline=monotonic()+3
            while monotonic()<deadline:
                status=rpc(3,"status")
                if status["applied_phase"]=="noon" and not status["busy"]:break
                sleep(.02)
            else:self.fail("Native result did not settle")
            self.assertFalse(rpc(4,"pause")["settings"]["automatic"])
            self.wall+=timedelta(hours=6);self.steady+=21600
            sleep(.15)
            self.assertTrue(self.writes.empty())
        finally:
            requests.close()
            thread.join(5);collector.join(5)
        self.assertFalse(thread.is_alive())
        self.assertFalse(collector.is_alive())
        self.assertTrue(errors.empty(),list(errors.queue))
        self.assertFalse(self.instances[0].runtime.busy)
        self.assertFalse(load_settings(self.root).automatic)

    def test_blocked_backup_never_blocks_pause_and_coalesces_latest_revision(self):
        entered,release=Event(),Event()
        observed=[]
        def backup(progress):
            observed.append(load_settings(self.root).automatic)
            if len(observed)==1:
                entered.set()
                if not release.wait(5):raise RuntimeError("fixture timeout")
            return 2,0
        session=RuntimeProfileSession(self.root,load_settings(self.root),None,backup_operation=backup)
        try:
            session.resume()
            self.assertTrue(entered.wait(2))
            result=session.pause()
            self.assertFalse(result["settings"]["automatic"])
            self.assertFalse(load_settings(self.root).automatic)
            self.assertEqual(result["backup"]["state"],"pending")
            session.resume()
            session.pause()
            self.assertEqual(observed,[True])
            self.assertEqual(session.backups.requested,4)
            release.set()
            session.drain_backups()
            self.assertEqual(observed,[True,False])
            self.assertEqual(session.status()["backup"],{"state":"verified","count":2,"damaged":0})
        finally:
            release.set()
            session.close()

    def test_failed_generation_never_claims_verified_or_grants_restore(self):
        def fail(progress):raise OSError("fixture")
        session=RuntimeProfileSession(self.root,load_settings(self.root),None,backup_operation=fail)
        try:
            session.resume()
            session.pause()
            session.drain_backups()
            self.assertEqual(session.status()["backup"],{"state":"pending","failed":True})
            with self.assertRaisesRegex(ValueError,"pre-restore"):
                session.require_recovery_generation()
            self.assertFalse(load_settings(self.root).automatic)
        finally:session.close()
