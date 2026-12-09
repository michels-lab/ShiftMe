import tempfile
import time
import unittest
from pathlib import Path
from threading import Event
from shiftme.archive_preview import PreviewJob,PreviewCancelled
from shiftme.full_backup import export_library,inspect_library
from shiftme.core import PHASES,Settings,save_settings
from shiftme.library import create_theme
from shiftme.art import scene

class ArchivePreviewTests(unittest.TestCase):
    def wait(self,job):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            result=job.poll()
            if result is not None:
                return result
            time.sleep(.01)
        job.cancel()
        self.fail("preview worker did not finish")

    def test_worker_progress_and_result(self):
        job=PreviewJob(lambda report:(report("validated",3,4),42)[1])
        job.start()
        self.assertEqual(self.wait(job),(True,42))
        self.assertEqual(job.snapshot()[:3],("validated",3,4))

    def test_cancel_at_checkpoint(self):
        entered=Event()
        release=Event()
        self.addCleanup(release.set)
        def operation(report):
            entered.set()
            release.wait(3)
            report("checkpoint",1,1)
            self.fail("cancelled job must not continue")
        job=PreviewJob(operation)
        job.start()
        self.assertTrue(entered.wait(2))
        job.cancel()
        release.set()
        ok,error=self.wait(job)
        self.assertFalse(ok)
        self.assertIsInstance(error,PreviewCancelled)

    def test_failure_is_delivered_to_gui(self):
        def operation(report):
            raise OSError("read error")
        job=PreviewJob(operation)
        job.start()
        ok,error=self.wait(job)
        self.assertFalse(ok)
        self.assertIsInstance(error,OSError)

    def test_real_archive_progress_and_cancel_never_write_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"profile"
            ident=create_theme(root,"Example",{p:scene(p,16,16) for p in PHASES})
            settings=Settings(theme=ident)
            save_settings(root,settings)
            path=Path(tmp)/"backup.shiftmelibrary"
            export_library(root,settings,path)
            before={p:p.read_bytes() for p in root.rglob("*") if p.is_file()}
            archive=path.read_bytes()
            progress=[]
            result=inspect_library(path,with_receipt=True,progress=lambda *args:progress.append(args))
            self.assertEqual(result[:2],(settings,("Example",)))
            self.assertIn(("Validando imágenes",4,4),progress)
            self.assertEqual(progress[-1][0],"Verificando que el archivo no cambió")
            def stop(label,done,total):
                if label=="Validando imágenes":
                    raise PreviewCancelled()
            with self.assertRaises(PreviewCancelled):
                inspect_library(path,with_receipt=True,progress=stop)
            self.assertEqual(path.read_bytes(),archive)
            self.assertEqual({p:p.read_bytes() for p in root.rglob("*") if p.is_file()},before)

    def test_confirmed_writer_ignores_cancel_and_returns_real_result(self):
        entered=Event()
        release=Event()
        self.addCleanup(release.set)
        def operation(report):
            entered.set()
            release.wait(3)
            report("Commit",1,1)
            return "published"
        job=PreviewJob(operation,cancellable=False)
        job.start()
        self.assertTrue(entered.wait(2))
        job.cancel()
        self.assertFalse(job.cancelling)
        release.set()
        self.assertEqual(self.wait(job),(True,"published"))
