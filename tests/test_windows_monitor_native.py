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
            root=Path(tmp); source=root/"source.bmp"; source.write_bytes(scene("dawn",128,72))
            try:
                plan=MonitorAdapter(root,native_desktop).apply(source,"fit_all")
                with native_desktop() as desktop:
                    self.assertEqual(topology(desktop.monitors()),rows)
                    for device,path in plan.items():
                        self.assertTrue(same_path(desktop.wallpaper(device),str(path)))
                    self.assertEqual(desktop.position(),position)
                print("NATIVE_PER_MONITOR_READBACK_PASS",len(plan),flush=True)
            finally:
                with native_desktop() as desktop:
                    for device,path in prior.items():
                        desktop.set_wallpaper(device,path)
                    for device,path in prior.items():
                        self.assertTrue(same_path(desktop.wallpaper(device),path))
