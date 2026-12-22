from ui_wait import preview as wait_preview, wallpaper as wait_wallpaper, close as close_app
import tempfile
from contextlib import nullcontext
from pathlib import Path
import unittest
from shiftme.art import scene
from shiftme.core import Settings, save_settings, load_settings, bmp_info
from shiftme.monitor_wallpaper import Monitor, MonitorAdapter, topology, restorable

class Desktop:
    def __init__(self,old):
        self.rows=[Monitor("left",(-1920,0,0,1080)),Monitor("right",(0,0,1080,1920))]
        self.paths={m.device:str(old) for m in self.rows}
        self.calls=[]
        self.fail=None
        self.mode=4
        self.flags=1
    def monitors(self): return self.rows
    def position(self): return self.mode
    def status(self): return self.flags
    def wallpaper(self,device): return self.paths[device]
    def set_wallpaper(self,device,path):
        self.calls.append((device,path))
        self.paths[device]=path
        if self.fail and self.fail(device,path):
            raise OSError("fixture setter failed after mutation")

class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"source.bmp"; self.source.write_bytes(scene("dawn",128,72))
        self.old=self.root/"old.bmp"; self.old.write_bytes(scene("night",32,18))
        self.os=Desktop(self.old)
        self.adapter=MonitorAdapter(self.root,lambda:nullcontext(self.os))
    def test_mixed_orientation_correct_dimensions_and_no_original_mutation(self):
        raw=self.source.read_bytes()
        plan=self.adapter.apply(self.source,"fit_all")
        self.assertEqual(bmp_info(plan["left"].read_bytes())[:2],(1920,1080))
        self.assertEqual(bmp_info(plan["right"].read_bytes())[:2],(1080,1920))
        self.assertNotEqual(plan["left"],plan["right"])
        self.assertTrue(all(p.is_file() for p in plan.values()))
        self.assertEqual(self.source.read_bytes(),raw)
        self.assertEqual(self.os.mode,4)
        self.assertEqual(self.old.read_bytes(),scene("night",32,18))
        unknown=plan["left"].parent/"do-not-remove.txt"; unknown.write_text("keep")
        second=self.adapter.apply(self.source,"fill_all")
        self.assertTrue(all(p.exists() for p in [*plan.values(),*second.values()]))
        self.assertTrue(unknown.is_file())
    def test_partial_failure_restores_even_failed_mutation(self):
        self.os.fail=lambda d,p:d=="right" and p!=str(self.old)
        with self.assertRaisesRegex(OSError,"prior wallpapers restored"):
            self.adapter.apply(self.source,"fill_all")
        self.assertEqual(self.os.paths,{"left":str(self.old),"right":str(self.old)})
        self.assertEqual([x[0] for x in self.os.calls],["left","right","right","left"])
    def test_failed_rollback_is_explicit_and_keeps_generated_files(self):
        self.os.fail=lambda d,p:d=="right"
        with self.assertRaisesRegex(OSError,"rollback incomplete"):
            self.adapter.apply(self.source,"fit_all")
        self.assertTrue(list((self.root/"generated"/"per-monitor").glob("*.bmp")))
    def test_span_slideshow_missing_old_and_invalid_geometry_never_mutate(self):
        self.os.mode=5
        with self.assertRaises(ValueError): self.adapter.apply(self.source,"fit_all")
        self.os.mode=4; self.os.flags=3
        with self.assertRaises(ValueError): self.adapter.apply(self.source,"fit_all")
        self.os.flags=1; self.os.paths["right"]="missing"
        with self.assertRaises(ValueError): self.adapter.apply(self.source,"fit_all")
        self.os.paths["right"]=str(self.old)
        self.os.rows.append(self.os.rows[0])
        with self.assertRaises(ValueError): self.adapter.apply(self.source,"fit_all")
        self.assertEqual(self.os.calls,[])
    def test_topology_change_before_apply_refused(self):
        initial=list(self.os.rows); calls=[0]
        def monitors():
            calls[0]+=1
            return initial if calls[0]==1 else initial[:1]
        self.os.monitors=monitors
        with self.assertRaisesRegex(ValueError,"topology"):
            self.adapter.apply(self.source,"fit_all")
        self.assertEqual(self.os.calls,[])
    def test_new_modes_roundtrip_without_implicit_opt_in(self):
        for mode in ("fit_all","fill_all"):
            expected=Settings(display_mode=mode)
            save_settings(self.root,expected)
            self.assertEqual(load_settings(self.root),expected)

    def test_portable_library_preserves_new_mode_and_pauses(self):
        from shiftme.full_backup import export_library, import_library
        from shiftme.library import create_theme, originals
        from shiftme.core import PHASES
        profile=self.root/"profile"; profile.mkdir()
        images={p:scene(p,32,18) for p in PHASES}
        ident=create_theme(profile,"Mixed display",images)
        settings=Settings(theme=ident,display_mode="fill_all",automatic=True)
        save_settings(profile,settings)
        backup=self.root/"mixed.shiftmelibrary"
        export_library(profile,settings,backup)
        dest=self.root/"restored"; dest.mkdir()
        actual,count=import_library(dest,backup,Settings())
        self.assertEqual(count,1)
        self.assertEqual(actual.display_mode,"fill_all")
        self.assertFalse(actual.automatic)
        self.assertEqual(originals(dest,actual.theme)[1],images)

    def test_topology_change_after_first_write_rolls_back(self):
        initial=list(self.os.rows)
        def monitors():
            return initial if not self.os.calls else initial[:1]
        self.os.monitors=monitors
        with self.assertRaisesRegex(OSError,"prior wallpapers restored"):
            self.adapter.apply(self.source,"fill_all")
        self.assertEqual(self.os.paths,{"left":str(self.old),"right":str(self.old)})

    def test_readback_mismatch_restores(self):
        actual=self.os.wallpaper
        def observed(device):
            if device=="right" and self.os.paths[device]!=str(self.old):
                return str(self.old)
            return actual(device)
        self.os.wallpaper=observed
        with self.assertRaisesRegex(OSError,"prior wallpapers restored"):
            self.adapter.apply(self.source,"fit_all")
        self.assertEqual(self.os.paths,{"left":str(self.old),"right":str(self.old)})

import os
import gc

@unittest.skipUnless(os.environ.get("SHIFTME_UI_SMOKE")=="1","Requires Tk display")
class MonitorUI(unittest.TestCase):
    def test_explicit_modes_and_primary_fallback_in_real_tk(self):
        import tkinter as tk
        from shiftme.__main__ import App
        from unittest.mock import patch
        from shiftme.core import PHASES
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=root/"old.bmp"; old.write_bytes(scene("night",32,18))
            desktop=Desktop(old)
            desktop.rows=[Monitor("left",(-160,0,0,90)),Monitor("right",(0,0,90,160))]
            window=tk.Tk(); app=None
            primary=[]
            try:
                app=App(window,root,adapter=primary.append,start_timer=False,monitor_backend=lambda:nullcontext(desktop))
                app.display_var.set("Ajustar todas")
                app.show_preview()
                wait_preview(app); window.update()
                self.assertTrue(app.preview.cget("image"))
                from PIL import Image
                from shiftme.monitor_preview import WIDTH
                expected=Image.new("RGB",(WIDTH,max(130,min(285,app._preview_height))))
                expected.thumbnail((app._preview_width,app._preview_height),Image.Resampling.LANCZOS)
                self.assertEqual((app.photo.width(),app.photo.height()),expected.size)
                self.assertLessEqual(app.photo.width(),app.preview_host.winfo_width())
                self.assertLessEqual(app.photo.height(),app.preview_host.winfo_height())
                self.assertEqual(tuple(app.photo.get(0,0)),(16,23,33))
                self.assertEqual(desktop.calls,[])
                self.assertTrue(app.save())
                self.assertEqual(load_settings(root).display_mode,"fit_all")
                self.assertFalse(load_settings(root).automatic)
                app.apply(); wait_wallpaper(app)
                self.assertEqual(len(desktop.calls),2)
                self.assertEqual(primary,[])
                with patch("shiftme.__main__.messagebox.showinfo") as info:
                    app.inspect_displays()
                    self.assertIn("160 × 90",info.call_args.args[1])
                    self.assertIn("90 × 160",info.call_args.args[1])
                app.display_var.set("Windows")
                app.apply(); wait_wallpaper(app)
                self.assertEqual(len(primary),1)
                self.assertEqual(len(desktop.calls),2)
            finally:
                if app is not None: close_app(app)
                else: window.destroy()
                del app,window
                gc.collect()

class MonitorPathTests(unittest.TestCase):
    def test_active_aliases_resolve_to_same_file(self):
        from shiftme.monitor_wallpaper import canonical_path,same_path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"active.bmp"; path.write_bytes(scene("day",32,18))
            alias=path.parent/"."/"active.bmp"
            self.assertTrue(same_path(path,alias))
            self.assertEqual(canonical_path(path),canonical_path(alias))
            if os.name=="nt":
                import ctypes as c
                from ctypes import wintypes as w
                f=c.WinDLL("kernel32",use_last_error=True).GetShortPathNameW
                f.argtypes=(w.LPCWSTR,w.LPWSTR,w.DWORD); f.restype=w.DWORD
                buf=c.create_unicode_buffer(32768)
                n=f(str(path),buf,len(buf))
                if 0<n<len(buf):
                    self.assertTrue(same_path(path,buf.value))
                    self.assertEqual(canonical_path(path),canonical_path(buf.value))

class MonitorInterference(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.old=self.root/"old.bmp"
        self.old.write_bytes(scene("night",32,18))
        self.external=self.root/"external.bmp"
        self.external.write_bytes(scene("day",32,18))
        self.desktop=Desktop(self.old)
        self.desktop.rows=[Monitor("left",(-64,0,0,36)),Monitor("right",(0,0,36,64))]
        self.adapter=MonitorAdapter(self.root,lambda:nullcontext(self.desktop))
        self.raw=scene("dawn",64,36)

    def change_after_first(self,callback):
        def on_write(device,path):
            if len(self.desktop.calls)==1:
                callback()
            return False
        self.desktop.fail=on_write

    def test_changed_pending_display_never_written_and_retry_uses_new_snapshot(self):
        self.change_after_first(lambda:self.desktop.paths.update(right=str(self.external)))
        with self.assertRaisesRegex(OSError,"prior wallpapers restored"):
            self.adapter.apply_bitmap(self.raw,"fit_all")
        self.assertEqual([d for d,_ in self.desktop.calls],["left","left"])
        self.assertEqual(self.desktop.paths,{"left":str(self.old),"right":str(self.external)})
        plan=self.adapter.apply_bitmap(self.raw,"fit_all")
        self.assertEqual(self.desktop.paths,{d:str(p) for d,p in plan.items()})

    def test_external_change_on_first_screen_wins_over_rollback(self):
        self.change_after_first(lambda:self.desktop.paths.update(left=str(self.external)))
        with self.assertRaisesRegex(OSError,"rollback incomplete"):
            self.adapter.apply_bitmap(self.raw,"fill_all")
        self.assertEqual(len(self.desktop.calls),1)
        self.assertEqual(self.desktop.paths["left"],str(self.external))

    def test_disconnected_screen_is_never_targeted_again(self):
        self.change_after_first(lambda:self.desktop.rows.pop(0))
        with self.assertRaisesRegex(OSError,"rollback incomplete"):
            self.adapter.apply_bitmap(self.raw,"fit_all")
        self.assertEqual(len(self.desktop.calls),1)

    def test_slideshow_transition_prevents_more_writes(self):
        self.change_after_first(lambda:setattr(self.desktop,"flags",3))
        with self.assertRaisesRegex(OSError,"rollback incomplete"):
            self.adapter.apply_bitmap(self.raw,"fit_all")
        self.assertEqual(len(self.desktop.calls),1)

    def test_replaced_original_at_same_path_is_never_restored(self):
        self.change_after_first(lambda:self.old.write_bytes(scene("noon",48,36)))
        with self.assertRaisesRegex(OSError,"rollback incomplete"):
            self.adapter.apply_bitmap(self.raw,"fit_all")
        self.assertEqual(len(self.desktop.calls),1)

    def test_mutation_gate_change_aborts_before_any_setter(self):
        with self.assertRaisesRegex(OSError,"no monitor"):
            self.adapter.apply_bitmap(self.raw,"fit_all",before_apply=lambda:self.desktop.paths.update(right=str(self.external)))
        self.assertEqual(self.desktop.calls,[])

    def test_final_group_verification_detects_cross_monitor_restore_side_effect(self):
        def interfere(device,path):
            if len(self.desktop.calls)==4:
                self.desktop.paths["right"]=str(self.external)
            return len(self.desktop.calls)==2
        self.desktop.fail=interfere
        with self.assertRaisesRegex(OSError,"rollback incomplete"):
            self.adapter.apply_bitmap(self.raw,"fit_all")
        self.assertEqual(self.desktop.paths["right"],str(self.external))
