import unittest
from shiftme.startup_art import brand_layout,ambient_background,studio_image,startup_images

class StartupBrandTests(unittest.TestCase):
    def test_equal_aligned_marks_at_reference_viewports(self):
        for w,h,dpi in ((480,260,96),(600,320,120),(720,380,144),(960,520,192),(360,200,96)):
            with self.subTest(w=w,h=h,dpi=dpi):
                v=brand_layout(w,h,dpi)
                self.assertLess(v.product_x+v.side/2,v.studio_x-v.side/2)
                self.assertGreaterEqual(v.product_x-v.side/2,0)
                self.assertLessEqual(v.studio_x+v.side/2,w)
                self.assertGreaterEqual(v.logo_y-v.side/2,0)
                self.assertLess(v.logo_y+v.side/2,v.title_y)
                self.assertLess(v.credit_y,h)
                self.assertLessEqual(v.side,256)
                self.assertEqual(v.side,int(160*v.unit))
        self.assertEqual(brand_layout(480,260,96).side,160)

    def test_exact_official_assets_and_nonflat_reference_background(self):
        left,right=startup_images(160)
        self.assertEqual(left.size,(160,160))
        self.assertEqual(right.size,left.size)
        self.assertNotEqual(left.tobytes(),right.tobytes())
        self.assertEqual(studio_image(256).size,(256,256))
        bg=ambient_background(480,260)
        self.assertEqual(bg.size,(480,260))
        self.assertNotEqual(bg.getpixel((240,20)),bg.getpixel((240,240)))
        self.assertGreater(len(bg.getcolors(480*260)),100)
