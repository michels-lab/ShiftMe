import json
import tempfile
import unittest
from pathlib import Path
from io import BytesIO
from PIL import Image
from shiftme.art import scene
from shiftme.core import Settings,save_settings,load_settings,PHASES,bmp_info
from shiftme.display import render,preview,DisplayAdapter,bounded_size,CACHE_KEEP
from shiftme.library import create_theme,originals
from shiftme.recovery import export_selected,import_selected
from shiftme.full_backup import export_library,import_library

def solid():
    out=BytesIO()
    Image.new("RGB",(40,20),(255,0,0)).save(out,format="BMP")
    return out.getvalue()

class DisplayTests(unittest.TestCase):
    def test_fit_and_fill_keep_aspect(self):
        data=solid()
        with Image.open(BytesIO(render(data,(20,40),"fit"))) as fit:
            self.assertEqual(fit.size,(20,40))
            self.assertEqual(fit.getpixel((0,0)),(0,0,0))
            self.assertEqual(fit.getpixel((10,20)),(255,0,0))
        with Image.open(BytesIO(render(data,(20,40),"fill"))) as fill:
            self.assertEqual(fill.size,(20,40))
            self.assertEqual(fill.getpixel((0,0)),(255,0,0))
        self.assertEqual(preview(data,(1920,1080),"system"),data)
        self.assertEqual(bmp_info(preview(data,(1920,1080),"fit"))[:2],(560,315))
        self.assertEqual(bounded_size((7680,4320)),(4096,2304))
        with self.assertRaises(ValueError): render(data,(0,100),"fill")
    def test_adapter_cache_does_not_mutate_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"original.bmp"; source.write_bytes(solid())
            calls=[]
            size=[20,40]
            adapter=DisplayAdapter(root,calls.append,lambda:tuple(size))
            adapter.apply(source,"system")
            self.assertEqual(calls,[source])
            adapter.apply(source,"fill")
            first=calls[-1]
            adapter.apply(source,"fill")
            self.assertEqual(first,calls[-1])
            (first.parent/"do-not-remove.txt").write_text("keep")
            for i in range(1,15):
                size[0]=20+i
                adapter.apply(source,"fill")
            self.assertLessEqual(len(list(first.parent.glob("*.bmp"))),CACHE_KEEP)
            self.assertTrue(calls[-1].is_file())
            self.assertEqual(source.read_bytes(),solid())
            self.assertTrue((first.parent/"do-not-remove.txt").exists())
    def test_failed_os_apply_preserves_previous_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/"original.bmp"; source.write_bytes(solid())
            calls=[]
            size=[20,40]
            def apply(path):
                if len(calls)>=CACHE_KEEP: raise OSError("fixture")
                calls.append(path)
            adapter=DisplayAdapter(root,apply,lambda:tuple(size))
            for i in range(CACHE_KEEP):
                size[0]=20+i
                adapter.apply(source,"fit")
            size[0]=100
            with self.assertRaises(OSError): adapter.apply(source,"fit")
            self.assertTrue(all(p.exists() for p in calls))
    def test_schema1_migration_and_unknown_rejected(self):
        legacy={"schema":1,"times":["06:00","09:00","17:00","20:00"],"theme":"horizon","automatic":True}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); path=root/"settings.json"; path.write_text(json.dumps(legacy))
            old=load_settings(root)
            self.assertEqual(old.display_mode,"system")
            self.assertFalse(old.automatic)
            self.assertEqual(json.loads(path.read_text()),legacy)
            save_settings(root,Settings(display_mode="fill"),expected=old)
            self.assertEqual(load_settings(root).display_mode,"fill")
            self.assertEqual(json.loads((root/"settings.backup1.json").read_text()),legacy)
        with self.assertRaises(ValueError): Settings(display_mode="stretch")
        with self.assertRaises(KeyError): Settings.decode({**legacy,"schema":2})
    def test_both_backup_formats_preserve_mode_pause_and_originals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/"source"; target=root/"target"; other=root/"other"
            images={p:scene(p,32,18) for p in PHASES}
            theme=create_theme(src,"Fixture",images)
            settings=Settings(theme=theme,automatic=True,display_mode="fit")
            save_settings(src,settings)
            one=root/"one.shiftme"; all_=root/"all.shiftmelibrary"
            export_selected(src,settings,one); export_library(src,settings,all_)
            restored=import_selected(target,one,Settings())
            full,count=import_library(other,all_,Settings())
            self.assertEqual(count,1)
            for folder,obj in ((target,restored),(other,full)):
                self.assertEqual(obj.display_mode,"fit")
                self.assertFalse(obj.automatic)
                self.assertEqual(originals(folder,obj.theme)[1],images)
                self.assertEqual(load_settings(folder),obj)
