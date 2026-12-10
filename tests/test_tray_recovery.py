"""Tray registration recovery is driven by the native message pump, not sleeps."""
import os
import unittest
from collections import deque
from shiftme.tray import TrayRegistration

class TrayRegistrationTests(unittest.TestCase):
    def make(self,add_results,modify_results=()):
        adds=deque(add_results); mods=deque(modify_results)
        events=[]; operations=[]; timers=[]
        def add():
            operations.append("add")
            return adds.popleft() if adds else False
        def modify():
            operations.append("modify")
            return mods.popleft() if mods else False
        def arm(seconds):
            timers.append(seconds)
            operations.append(("arm",seconds))
        reg=TrayRegistration(add,modify,lambda:operations.append("remove"),
                             arm,lambda:operations.append("disarm"),
                             lambda event,detail:events.append((event,detail)))
        return reg,events,operations,timers
    def test_startup_failure_recovers_without_false_ready_or_duplicate_timers(self):
        reg,events,ops,timers=self.make([False,False,True])
        reg.reconcile()
        self.assertFalse(reg.ready)
        self.assertEqual([x[0] for x in events],["error"])
        self.assertEqual(timers,[1])
        reg.reconcile()
        self.assertEqual(timers,[1])
        reg.retry()
        self.assertEqual(timers,[1,2])
        self.assertEqual([x[0] for x in events],["error"])
        reg.retry()
        self.assertTrue(reg.ready)
        self.assertFalse(reg.pending)
        self.assertEqual([x[0] for x in events],["error","ready"])
        reg.retry()
        self.assertEqual(ops.count("add"),3)
        reg.close(); reg.close()
        self.assertEqual(ops.count("remove"),1)
    def test_explorer_restart_and_duplicate_notification(self):
        reg,events,ops,timers=self.make([True,False,False,True],[False,True])
        reg.reconcile()
        reg.reconcile(restart=True)
        self.assertFalse(reg.ready)
        self.assertEqual(timers,[1])
        reg.retry()
        self.assertTrue(reg.ready)
        self.assertEqual([e[0] for e in events],["ready","error","ready"])
        reg.reconcile(restart=True)
        self.assertTrue(reg.ready)
        self.assertEqual(timers,[1])
    def test_retry_backoff_is_capped_and_close_cancels_pending(self):
        reg,events,ops,timers=self.make([])
        reg.reconcile()
        for _ in range(9): reg.retry()
        self.assertEqual(timers,[1,2,4,8,15,30,30,30,30,30])
        self.assertEqual([e[0] for e in events],["error"])
        count=len(ops)
        reg.close()
        self.assertEqual(ops[count:],["disarm","remove"])
        reg.retry(); reg.reconcile(restart=True)
        self.assertEqual(ops[count:],["disarm","remove"])
        self.assertFalse(reg.ready)

@unittest.skipUnless(os.name=="nt" and os.environ.get("GITHUB_ACTIONS")=="true"
    and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted Windows only")
class NativeTrayRecovery(unittest.TestCase):
    def test_duplicate_taskbar_created_and_real_close(self):
        import ctypes as c
        from ctypes import wintypes as w
        from time import monotonic
        from shiftme.tray import NativeTray
        tray=NativeTray(); tray.start()
        try:
            self.assertEqual(tray.events.get(timeout=20)[0],"ready")
            user=c.WinDLL("user32",use_last_error=True)
            register=user.RegisterWindowMessageW
            register.argtypes=(w.LPCWSTR,); register.restype=w.UINT
            post=user.PostMessageW
            post.argtypes=(w.HWND,w.UINT,w.WPARAM,w.LPARAM); post.restype=w.BOOL
            msg=register("TaskbarCreated")
            self.assertTrue(msg)
            self.assertTrue(post(tray._hwnd,msg,0,0))
            deadline=monotonic()+15
            while True:
                event,detail=tray.events.get(timeout=max(.1,deadline-monotonic()))
                if event=="ready": break
                self.assertNotEqual(event,"stopped",detail)
                self.assertLess(monotonic(),deadline)
        finally:
            tray.stop()
        self.assertFalse(tray._thread.is_alive())
