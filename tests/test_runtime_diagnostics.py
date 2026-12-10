from datetime import datetime,timezone
import json
import tempfile
import unittest
from pathlib import Path
from contextlib import contextmanager
from shiftme.core import Settings
from shiftme.runtime_diagnostics import Journal,MAX_EVENTS,export_report
from shiftme.monitor_wallpaper import Monitor,MonitorAdapter

class SessionDiagnostics(unittest.TestCase):
    def test_bounded_anonymous_events_and_repeat_suppression(self):
        wall=lambda:datetime(2026,12,10,12,tzinfo=timezone.utc)
        j=Journal(wall=wall,steady=lambda:2)
        state=Settings(theme="a"*32,automatic=True,display_mode="fit_all")
        j.record("session-start",state,background=True)
        for _ in range(5): j.record("timer-retry",state)
        self.assertEqual(len(j.events),2)
        for _ in range(MAX_EVENTS): j.record("native-resume",state)
        report=j.snapshot(state,startup="on",tray=True)
        self.assertEqual(len(report["events"]),MAX_EVENTS)
        self.assertEqual(report["dropped_events"],2)
        self.assertNotIn(state.theme,json.dumps(report))
        self.assertTrue(report["current"]["automatic"])
        with self.assertRaises(ValueError): j.record("C:/private/filename",state)
    def test_export_exclusive_no_profile_or_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); root=p/"profile"; root.mkdir()
            out=p/"diagnostics.json"
            j=Journal(); j.record("session-start",Settings(),background=False)
            report=j.snapshot(Settings())
            export_report(root,out,report)
            self.assertEqual(json.loads(out.read_text()),report)
            with self.assertRaises(FileExistsError): export_report(root,out,{})
            with self.assertRaises(ValueError): export_report(root,root/"inside.json",report)
            self.assertEqual(list(root.iterdir()),[])
    def test_readonly_monitor_preflight_no_paths_and_no_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"private.jpg"; p.write_bytes(b"fixture")
            class Backend:
                def monitors(self): return [Monitor("private-id",(0,0,1920,1080))]
                def status(self): return 1
                def position(self): return 4
                def wallpaper(self,_): return str(p)
                def set_wallpaper(self,*a): raise AssertionError("No mutation")
            backend=Backend()
            @contextmanager
            def factory(): yield backend
            adapter=MonitorAdapter(Path(tmp),factory)
            report=adapter.diagnostics()
            self.assertEqual(report["per_monitor"],"ready")
            self.assertEqual(report["screens"][0]["width"],1920)
            self.assertNotIn("private",json.dumps(report))
            p.unlink()
            self.assertEqual(adapter.diagnostics()["per_monitor"],"not-restorable")
            backend.status=lambda:2
            self.assertEqual(adapter.diagnostics()["per_monitor"],"not-static")
            backend.status=lambda:1; backend.position=lambda:5
            self.assertEqual(adapter.diagnostics()["per_monitor"],"unsupported-position")
