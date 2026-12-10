import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from shiftme.core import (Schedule,Settings,Controller,PHASES,load_settings,save_settings,import_theme,theme_path,bmp_info)
from shiftme.art import scene,preview_ppm

class CoreTest(unittest.TestCase):
    def test_every_minute(self):
        s=Schedule()
        counts={p:0 for p in PHASES}
        for m in range(1440):
            counts[s.phase(datetime(2026,12,9,m//60,m%60))]+=1
        self.assertEqual(counts,{"midnight":360,"dawn":180,"day":180,"noon":300,"dusk":180,"night":240})
        for h,m,phase in [(0,0,"midnight"),(5,59,"midnight"),(6,0,"dawn"),(9,0,"day"),(12,0,"noon"),(17,0,"dusk"),(20,0,"night"),(23,59,"night")]:
            self.assertEqual(s.phase(datetime(2026,12,9,h,m)),phase)

    def test_schedule_validation(self):
        for times in [("00:00","09:00","06:00","12:00","17:00","20:00"),("00:00","6:00","09:00","12:00","17:00","20:00"),("00:00","06:00","06:00","12:00","17:00","20:00"),("00:00","06:00","09:00","12:00","17:00","24:00"),("06:00","09:00","17:00","20:00"),()]:
            with self.subTest(times=times),self.assertRaises(ValueError):
                Schedule(times)
        self.assertEqual(Schedule(("00:00","01:00","02:00","03:00","04:00","05:00")).phase(datetime(2026,12,9,0,0)),"midnight")

    def test_opt_in_dedupe_and_retry(self):
        calls=[]
        def adapter(p):
            calls.append(p)
            if len(calls)==1:
                raise OSError("simulated OS failure")
        c=Controller(adapter,lambda theme,phase:(theme,phase))
        t=datetime(2026,12,9,6)
        self.assertFalse(c.tick(Settings(),t))
        s=Settings(automatic=True)
        with self.assertRaises(OSError): c.tick(s,t)
        self.assertIsNone(c.last)
        self.assertTrue(c.tick(s,t))
        self.assertFalse(c.tick(s,t))
        self.assertTrue(c.tick(s,datetime(2026,12,9,20)))
        self.assertTrue(c.tick(Settings(),t,force=True))
        self.assertEqual(len(calls),4)
        self.assertFalse(c.tick(Settings(),t))
        self.assertTrue(c.tick(s,t))
        self.assertTrue(c.tick(s,datetime(2026,12,9,2)))
        self.assertTrue(c.tick(s,datetime(2026,12,9,12)))

    def test_persistence_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(load_settings(root),Settings())
            for flag in [False,True,False]:
                save_settings(root,Settings(automatic=flag))
            self.assertFalse(load_settings(root).automatic)
            self.assertTrue(json.loads((root/"settings.backup1.json").read_text())["automatic"])
            self.assertFalse(json.loads((root/"settings.backup2.json").read_text())["automatic"])
            p=root/"settings.json"
            p.write_text("{broken")
            with self.assertRaises(ValueError): save_settings(root,Settings())
            self.assertEqual(p.read_text(),"{broken")

    def test_missing_primary_preserves_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            save_settings(root,Settings(automatic=True))
            save_settings(root,Settings())
            backup=root/"settings.backup1.json"
            original=backup.read_bytes()
            (root/"settings.json").unlink()
            with self.assertRaises(ValueError): load_settings(root)
            with self.assertRaises(ValueError): save_settings(root,Settings())
            self.assertEqual(backup.read_bytes(),original)
            self.assertFalse((root/"settings.json").exists())

    def test_strict_schema(self):
        for patch in [{"schema":True},{"automatic":1},{"theme":"../outside"},{"times":"06:00"}]:
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                Settings.decode(Settings().encode()|patch)

    def test_scene_and_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            files={}
            for phase in PHASES:
                data=scene(phase,32,18)
                self.assertEqual(bmp_info(data)[:2],(32,18))
                self.assertTrue(preview_ppm(data).startswith(b"P6\n32 18\n255\n"))
                p=root/(phase+".bmp")
                p.write_bytes(data)
                files[phase]=p
            self.assertEqual(len(set(p.read_bytes() for p in files.values())),6)
            ident=import_theme(root,files)
            for phase in PHASES:
                self.assertEqual(theme_path(root,ident,phase).read_bytes(),files[phase].read_bytes())
            files["day"].write_bytes(b"bad")
            with self.assertRaises(ValueError): import_theme(root,files)
            self.assertEqual(len(list((root/"themes").iterdir())),1)
            with self.assertRaises(ValueError): theme_path(root,"../escape","day")
            with self.assertRaises(ValueError): bmp_info(scene("day",32,18)[:-1])

if __name__=="__main__":
    unittest.main()
