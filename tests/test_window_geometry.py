import unittest
from shiftme.window_geometry import WorkArea,fit_window


class InitialGeometryTests(unittest.TestCase):
    def test_large_display_preserves_preferred_client(self):
        self.assertEqual(fit_window(WorkArea(0,0,1920,1040),(1000,810)),(1000,810,448,83))

    def test_small_work_area_never_overlaps_reserved_chrome(self):
        for area in (WorkArea(0,0,1280,680),WorkArea(40,30,1024,740),WorkArea(0,0,640,480)):
            w,h,x,y=fit_window(area,(1000,810))
            self.assertGreaterEqual(x,area.x)
            self.assertGreaterEqual(y,area.y)
            self.assertLessEqual(x+w+24,area.x+area.width)
            self.assertLessEqual(y+h+64,area.y+area.height)
