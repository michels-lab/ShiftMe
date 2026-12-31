import unittest
from shiftme.preview_lifecycle import PreviewLifecycle,PreviewKey

def key(width=600,phase="night",revision=0):
    return PreviewKey("horizon",phase,"system",None,width,350,revision)

class PreviewContinuity(unittest.TestCase):
    def test_hidden_restore_reuses_exact_frame_without_job(self):
        lane=PreviewLifecycle()
        self.assertEqual(lane.request(key()),"hidden")
        lane.visibility(True)
        self.assertEqual(lane.request(key()),"render")
        generation=lane.generation
        self.assertEqual(lane.request(key()),"pending")
        self.assertTrue(lane.finish(generation,True))
        for _ in range(30):
            lane.visibility(False)
            self.assertEqual(lane.request(key()),"hidden")
            lane.visibility(True)
            self.assertEqual(lane.request(key()),"reuse")

    def test_cancelled_worker_cannot_replace_new_selection_or_hidden_frame(self):
        lane=PreviewLifecycle(); lane.visibility(True)
        lane.request(key())
        earlier=lane.generation
        lane.visibility(False)
        self.assertFalse(lane.finish(earlier,True))
        lane.visibility(True)
        lane.request(key(phase="noon"))
        self.assertFalse(lane.finish(earlier,True))
        self.assertTrue(lane.finish(lane.generation,True))
        self.assertEqual(lane.rendered.phase,"noon")

    def test_resize_keeps_content_key_and_new_phase_does_not(self):
        lane=PreviewLifecycle(); lane.visibility(True)
        lane.request(key()); lane.finish(lane.generation,True)
        self.assertEqual(lane.rendered.content,key(800).content)
        self.assertNotEqual(lane.rendered.content,key(phase="noon").content)
        lane.request(key(800))
        self.assertEqual(lane.request(key()),"reuse")
        self.assertIsNone(lane.requested)

    def test_native_invalidation_requires_new_verification(self):
        lane=PreviewLifecycle(); lane.visibility(True)
        lane.request(key()); lane.finish(lane.generation,True)
        lane.invalidate()
        self.assertEqual(lane.request(key(revision=lane.revision)),"render")
        self.assertFalse(lane.finish(lane.generation-1,True))
        self.assertTrue(lane.finish(lane.generation,False))
        self.assertEqual(lane.request(key(revision=lane.revision)),"render")

    def test_hidden_native_invalidation_refreshes_only_when_visible(self):
        lane=PreviewLifecycle(); lane.visibility(True)
        lane.request(key()); lane.finish(lane.generation,True)
        lane.visibility(False)
        lane.invalidate()
        replacement=key(revision=lane.revision)
        self.assertEqual(lane.request(replacement),"hidden")
        self.assertIsNone(lane.requested)
        lane.visibility(True)
        self.assertEqual(lane.request(replacement),"render")
        self.assertTrue(lane.finish(lane.generation,True))
        self.assertEqual(lane.request(replacement),"reuse")
