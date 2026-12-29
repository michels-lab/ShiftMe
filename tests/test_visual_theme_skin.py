import unittest
from shiftme.visual_theme import ACCENT, BG, BORDER, CARD, HOVER, SURFACE, rounded_skin


class ThemeSkinTests(unittest.TestCase):
    def test_card_retains_fill_and_background_at_corner(self):
        image=rounded_skin(CARD,BORDER,12,outer=BG)
        self.assertEqual(image.size,(29,29))
        self.assertEqual(image.getpixel((0,0)),(7,9,20,255))
        self.assertEqual(image.getpixel((14,14)),(16,23,42,255))

    def test_hover_skin_has_distinct_fill_and_transparent_corner(self):
        normal=rounded_skin(SURFACE,BORDER,7)
        hover=rounded_skin(HOVER,ACCENT,7)
        self.assertEqual(normal.getpixel((0,0))[3],0)
        self.assertEqual(hover.getpixel((0,0))[3],0)
        self.assertNotEqual(normal.getpixel((9,9)),hover.getpixel((9,9)))
        self.assertNotEqual(normal.tobytes(),hover.tobytes())
