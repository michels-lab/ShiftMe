import unittest
from shiftme.native_events import NativeEventBatch, BATCH_MS


class NativeBatchTests(unittest.TestCase):
    def test_burst_has_one_leading_fence_and_all_distinct_reasons(self):
        batch=NativeEventBatch()
        self.assertTrue(batch.receive("display-change"))
        self.assertFalse(batch.receive("display-change"))
        self.assertFalse(batch.receive("system-resume"))
        self.assertFalse(batch.receive("session-unlock"))
        self.assertEqual(batch.take(),("system-resume","session-unlock","display-change"))
        self.assertEqual(batch.take(),())
        self.assertTrue(batch.receive("session-unlock"))
        self.assertEqual(batch.take(),("session-unlock",))
        self.assertEqual(BATCH_MS,250)

    def test_unknown_event_cannot_pollute_pending_batch(self):
        batch=NativeEventBatch()
        with self.assertRaises(ValueError):
            batch.receive("pause")
        self.assertFalse(batch.pending)
        self.assertTrue(batch.receive("system-resume"))
        with self.assertRaises(ValueError):
            batch.receive("foreign")
        self.assertEqual(batch.take(),("system-resume",))
