"""Reject empty, stale and partially painted workspace capture fixtures."""
import unittest
from PIL import Image,ImageDraw
from tools.workspace_pixels import stable_frame,workspace_painted


def composed(surface):
    # Synthetic geometry, not a substitute for a real screenshot.
    im=Image.new("RGB",(840,710),"#10172a")
    draw=ImageDraw.Draw(im)
    def ink(x,y,n=16):
        # Multiple separated glyph-shaped clusters in a text line.
        for i in range(n):
            draw.rectangle((x+i*6,y,x+i*6+2,y+7),fill="#eef4ff")
    ink(675,48); ink(40,172)
    if surface=="home":
        ink(40,235);ink(690,188);ink(70,570,40);ink(728,570,10);ink(735,280,10);ink(725,623,10)
    elif surface=="schedule":
        for y in (278,322,386,467,498):
            ink(50,y);ink(520,y)
        ink(180,467)
    else:
        for y in (292,332,372,412,452):
            ink(65,y);ink(520,y)
        ink(95,550)
    return im


class WorkspacePixels(unittest.TestCase):
    def test_about_requires_both_identity_images_and_text(self):
        image=Image.new("RGB",(808,633),"#10172a")
        draw=ImageDraw.Draw(image)
        for box in ((100,215,320,350),(460,213,700,325)):
            draw.rectangle(box,fill="#f3ae56")
            draw.rectangle((box[0]+20,box[1]+20,box[2]-20,box[3]-20),fill="#3249b5")
        for box in ((130,365,240,374),(535,358,660,367),(60,450,160,460),(60,485,160,495),(50,580,160,589)):
            draw.rectangle(box,fill="#eef4ff")
        self.assertIsNone(workspace_painted(image,"about"))
        for box,name in (((90,211,355,357),"portrait"),((445,200,730,335),"studio-lockup")):
            damaged=image.copy()
            ImageDraw.Draw(damaged).rectangle(box,fill="#10172a")
            self.assertIn(name,workspace_painted(damaged,"about"))

    def test_distinct_painted_surfaces(self):
        for surface in ("home","schedule","library"):
            with self.subTest(surface=surface):
                self.assertIsNone(workspace_painted(composed(surface),surface))
                self.assertIsNotNone(workspace_painted(Image.new("RGB",(840,710),"#10172a"),surface))
        self.assertIsNotNone(workspace_painted(composed("home"),"schedule"))
        self.assertIsNotNone(workspace_painted(composed("home"),"library"))

    def test_small_schedule_labels_use_separated_ink_not_large_area(self):
        image=composed("schedule")
        draw=ImageDraw.Draw(image)
        draw.rectangle((445,245,810,550),fill="#10172a")
        # Seven separate thin control labels, matching the reason the actual
        # complete compact Windows frame was incorrectly rejected.
        for y in (260,299,338,377,416,455,494):
            draw.rectangle((530,y,537,y+1),fill="#eef4ff")
        self.assertIsNone(workspace_painted(image,"schedule"))
        # Erasing three of those lines must still fail independently.
        draw.rectangle((445,410,810,550),fill="#10172a")
        self.assertIsNotNone(workspace_painted(image,"schedule"))

    def test_stale_compact_header_and_card_fail_after_wide_resize(self):
        im=composed("home")
        draw=ImageDraw.Draw(im)
        draw.rectangle((345,58,415,65),fill="#eef4ff")
        self.assertIn("stale header",workspace_painted(im,"home"))
        im=composed("home")
        ImageDraw.Draw(im).rectangle((660,302,839,509),fill="#070914")
        self.assertIn("card does not span",workspace_painted(im,"home"))

    def test_wide_home_old_gallery_button_and_right_controls_fail(self):
        image=composed("home")
        ImageDraw.Draw(image).rectangle((530,195,600,202),fill="#eef4ff")
        self.assertIn("stale gallery button",workspace_painted(image,"home"))
        image=composed("home")
        ImageDraw.Draw(image).rectangle((700,600,830,655),fill="#10172a")
        self.assertIn("bottom-right-action",workspace_painted(image,"home"))

    def test_missing_automatic_or_monitor_control_fails_independently(self):
        for region,reason in (((35,454,170,480),"automatic-checkbox"),
                              ((35,486,163,515),"monitor-control")):
            im=composed("schedule")
            ImageDraw.Draw(im).rectangle(region,fill="#10172a")
            self.assertIn(reason,workspace_painted(im,"schedule"))

    def test_stability_uses_real_client_not_desktop_or_resize_margins(self):
        image=composed("home")
        changed=image.copy()
        ImageDraw.Draw(changed).rectangle((0,0,7,709),fill="#ffffff")
        self.assertFalse(stable_frame(image,changed))
        self.assertTrue(stable_frame(image,changed,(8,31,832,702)))
        ImageDraw.Draw(changed).rectangle((100,100,250,300),fill="#ffffff")
        self.assertFalse(stable_frame(image,changed,(8,31,832,702)))

    def test_erased_controls_and_stable_incomplete_do_not_pass(self):
        image=composed("library")
        damaged=image.copy()
        ImageDraw.Draw(damaged).rectangle((430,278,820,510),fill="#10172a")
        self.assertIsNotNone(workspace_painted(damaged,"library"))
        self.assertTrue(stable_frame(damaged,damaged.copy()))
        self.assertFalse(stable_frame(image,Image.new("RGB",image.size,"#000000")))
        self.assertFalse(stable_frame(image,image.resize((680,710))))
