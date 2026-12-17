"""Separate hosted Windows VM for IDesktopWallpaper; avoid shared SPI cache state."""
import os
import tempfile
import unittest
from pathlib import Path
from shiftme.art import scene

@unittest.skipUnless(os.name=="nt" and os.environ.get("SHIFTME_NATIVE_SMOKE")=="1" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted Windows isolated desktop only")
class NativeMonitorWallpaper(unittest.TestCase):

    def test_actual_desktop_wallpaper_monitor_api(self):
        from shiftme.monitor_wallpaper import native_desktop,topology,MonitorAdapter,restorable,same_path
        with native_desktop() as desktop:
            rows=topology(desktop.monitors())
            self.assertTrue(all(min(m.size)>0 for m in rows))
            status=desktop.status()
            position=desktop.position()
            print("NATIVE_MONITOR_TOPOLOGY",len(rows),"status",status,"position",position,flush=True)
            if status!=1 or position not in (2,3,4):
                self.skipTest("Hosted desktop not in compatible static wallpaper mode")
            try:
                prior,_=restorable(desktop,rows)
            except ValueError as exc:
                self.skipTest(str(exc))
        with tempfile.TemporaryDirectory(prefix="shiftme-monitor-native-") as tmp:
            from time import monotonic,sleep
            from shiftme.wallpaper_engine import JobSlot,ApplyRequest,apply_request
            from shiftme.core import PHASES,Settings,save_settings
            from shiftme.library import create_theme
            root=Path(tmp)
            ident=create_theme(root,"Native worker",{p:scene(p,128,72) for p in PHASES})
            state=Settings(theme=ident,display_mode="fit_all")
            save_settings(root,state)
            slot=JobSlot()
            try:
                monitor=MonitorAdapter(root,native_desktop)
                from shiftme.wallpaper_engine import PreviewRequest,render_preview
                request=PreviewRequest(ident,"dawn","fit_all",None,220,monitor.monitors)
                slot.submit(lambda gate:render_preview(root,request,gate))
                slot.thread.join(timeout=25)
                preview=slot.poll()
                self.assertIsNotNone(preview)
                self.assertIsNone(preview.error)
                self.assertFalse(preview.mutated)
                self.assertTrue(preview.value.startswith(b"P6\n560 220\n255\n"))
                with native_desktop() as desktop:
                    for device,path in prior.items():
                        self.assertTrue(same_path(desktop.wallpaper(device),path))
                print("NATIVE_MONITOR_PREVIEW_PASS",len(rows),flush=True)
                slot.submit(lambda gate:apply_request(root,None,monitor,ApplyRequest(state,"dawn",state),gate))
                deadline=monotonic()+30
                result=None
                while result is None and monotonic()<deadline:
                    result=slot.poll()
                    sleep(.05)
                self.assertIsNotNone(result)
                self.assertIsNone(result.error)
                self.assertTrue(result.mutated)
                plan=result.value
                with native_desktop() as desktop:
                    self.assertEqual(topology(desktop.monitors()),rows)
                    for device,path in plan.items():
                        self.assertTrue(same_path(desktop.wallpaper(device),str(path)))
                    self.assertEqual(desktop.position(),position)
                print("NATIVE_PER_MONITOR_READBACK_PASS",len(plan),flush=True)
            finally:
                if slot.busy:
                    slot.cancel()
                    slot.thread.join()
                    slot.poll()
                with native_desktop() as desktop:
                    for device,path in prior.items():
                        desktop.set_wallpaper(device,path)
                    for device,path in prior.items():
                        self.assertTrue(same_path(desktop.wallpaper(device),path))
