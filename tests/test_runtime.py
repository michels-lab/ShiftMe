import unittest
from datetime import datetime, timedelta
from shiftme.core import Controller, Settings
from shiftme.runtime import RuntimeScheduler

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.wall=datetime(2026,12,9,10)
        self.steady=0
        self.calls=[]
        self.fail=False
        def adapter(key):
            self.calls.append(key)
            if self.fail:
                raise OSError("fixture")
        self.controller=Controller(adapter,lambda theme,phase:(theme,phase))
        self.scheduler=RuntimeScheduler(self.controller,wall=lambda:self.wall,steady=lambda:self.steady)
        self.on=Settings(automatic=True)
        self.off=Settings()
    def advance(self,seconds,wall=None):
        self.steady+=seconds
        self.wall+=timedelta(seconds=seconds if wall is None else wall)
    def tick(self,s=None):
        return self.scheduler.tick(self.on if s is None else s)
    def test_same_phase_suspend_reconciles_once(self):
        self.assertEqual(self.tick().state,"applied")
        self.advance(10)
        self.assertEqual(self.tick().state,"unchanged")
        self.advance(90)
        self.assertEqual(self.tick().state,"reconciled")
        self.advance(10)
        self.assertEqual(self.tick().state,"unchanged")
        self.assertEqual(len(self.calls),2)
    def test_wall_jump(self):
        self.tick()
        self.advance(10,36000)
        self.assertEqual(self.tick().state,"reconciled")
        self.assertEqual([p for _,p in self.calls],["day","night"])
        self.advance(10,-36000)
        self.assertEqual(self.tick().state,"reconciled")
        self.assertEqual(self.calls[-1][1],"day")
    def test_pause_and_manual_apply(self):
        self.tick()
        self.advance(3600)
        self.assertEqual(self.tick(self.off).state,"paused")
        self.assertEqual(len(self.calls),1)
        self.scheduler.apply_now(self.off)
        self.assertEqual(len(self.calls),2)
        self.advance(3600)
        self.assertEqual(self.tick(self.off).state,"paused")
        self.assertEqual(len(self.calls),2)
        self.assertEqual(self.tick().state,"applied")
    def test_bounded_retry_and_recovery(self):
        self.fail=True
        self.assertEqual(self.tick().retry_seconds,20)
        self.assertIsNone(self.controller.last)
        self.advance(10)
        self.assertEqual(self.tick().retry_seconds,10)
        self.assertEqual(len(self.calls),1)
        for elapsed,expected in [(10,40),(40,80),(80,120),(120,120)]:
            self.advance(elapsed)
            self.assertEqual(self.tick().retry_seconds,expected)
        self.fail=False
        self.advance(120)
        self.assertEqual(self.tick().state,"reconciled")
        self.advance(10)
        self.assertEqual(self.tick().state,"unchanged")
        self.assertEqual(len(self.calls),6)
    def test_new_phase_bypasses_retry(self):
        self.fail=True
        self.wall=datetime(2026,12,9,8,59,50)
        self.assertEqual(self.tick().state,"retry")
        self.advance(10)
        self.fail=False
        self.assertEqual(self.tick().state,"applied")
        self.assertEqual(self.calls[-1][1],"day")
    def test_explicit_apply_bypasses_retry(self):
        self.fail=True
        self.assertEqual(self.tick().state,"retry")
        with self.assertRaises(OSError):
            self.scheduler.apply_now(self.on)
        self.assertIsNone(self.controller.last)
        self.fail=False
        self.assertTrue(self.scheduler.apply_now(self.on))
        self.assertEqual(self.tick().state,"unchanged")
    def test_monotonic_reset(self):
        self.fail=True
        self.tick()
        self.advance(10)
        self.tick()
        self.steady=0
        self.fail=False
        self.assertEqual(self.tick().state,"reconciled")
