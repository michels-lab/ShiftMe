import unittest
from shiftme.home_geometry import home_geometry


class HomeGeometryTests(unittest.TestCase):
    def layout(self,w,h):
        return home_geometry(w,h,(153,27),(43,21),29,(191,21),(123,31),(99,31))
    
    def test_maximize_restore_recomputes_all_children_from_current_size(self):
        for w,h in ((636,381),(972,366),(796,381),(636,381),(606,318)):
            with self.subTest(w=w,h=h):
                layout=self.layout(w,h)
                boxes=[v for k,v in layout.items() if k!="phase_boxes"]+list(layout["phase_boxes"])
                for b in boxes:
                    self.assertGreater(b.width,0)
                    self.assertGreater(b.height,0)
                    self.assertGreaterEqual(b.x,0)
                    self.assertGreaterEqual(b.y,0)
                    self.assertLessEqual(b.x+b.width,w)
                    self.assertLessEqual(b.y+b.height,h)
                self.assertEqual(layout["preview"].x+layout["preview"].width,w-14)
                self.assertEqual(layout["apply"].x+layout["apply"].width,w-14)
                self.assertEqual(layout["phase_boxes"][-1].x+layout["phase_boxes"][-1].width,w-16)
                for i,a in enumerate(boxes):
                    for b in boxes[i+1:]:
                        self.assertFalse(max(a.x,b.x)<min(a.x+a.width,b.x+b.width) and max(a.y,b.y)<min(a.y+a.height,b.y+b.height))
        self.assertEqual(self.layout(636,381),self.layout(636,381))
