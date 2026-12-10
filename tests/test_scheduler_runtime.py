import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from shiftme.core import Controller,Settings,Schedule,PHASES
from shiftme.art import scene
from shiftme.library import create_theme,image_path

class SchedulerRuntime(unittest.TestCase):
    def test_clock_jump_theme_change_and_pause(self):
        calls=[]
        with tempfile.TemporaryDirectory() as tmp:
            images={p:scene(p,16,16) for p in PHASES}
            a=create_theme(tmp,"A",images)
            b=create_theme(tmp,"B",images)
            c=Controller(calls.append,lambda theme,phase:image_path(tmp,theme,phase))
            def at(h,m=0): return datetime(2026,12,9,h,m)
            s=Settings(theme=a,automatic=True)
            self.assertTrue(c.tick(s,at(8,59)))
            self.assertTrue(c.tick(s,at(9)))
            self.assertFalse(c.tick(s,at(11,59)))
            self.assertTrue(c.tick(s,at(12)))
            self.assertTrue(c.tick(s,at(22)))
            self.assertTrue(c.tick(s,at(6))) # clock jumps backwards
            self.assertTrue(c.tick(Settings(theme=b,automatic=True),at(6)))
            self.assertFalse(c.tick(Settings(theme=b),at(6)))
            self.assertTrue(c.tick(Settings(theme=b,automatic=True),at(6)))
            self.assertEqual([p.name for p in calls],["dawn.bmp","day.bmp","noon.bmp","night.bmp","dawn.bmp","dawn.bmp","dawn.bmp"])
            self.assertEqual(calls[-1].parent.name,b)
