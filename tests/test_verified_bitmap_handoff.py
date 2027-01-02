"""The checked collection bytes, not a second read of its mutable path, reach Windows."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shiftme.art import scene
from shiftme.core import PHASES,Settings,save_settings
from shiftme.library import create_theme,activation_bitmap
from shiftme.display import DisplayAdapter,render
from shiftme.wallpaper_engine import ApplyRequest,MutationGate,apply_request
from shiftme.windows import wallpaper_matches

class BitmapHandoff(unittest.TestCase):
    def fixture(self,root):
        images={p:scene(p,32,18) for p in PHASES}
        ident=create_theme(root,"Six",images)
        state=Settings(theme=ident)
        save_settings(root,state)
        return ident,images,state
    def test_selected_bytes_are_retained_in_single_full_verification(self):
        from shiftme import library
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); ident,images,_=self.fixture(root)
            calls=[]
            full_reads=[]
            read=library.read_bounded
            stream=library.verify_image_stream
            def changed(path,*args,**kwargs):
                name=Path(path).name
                calls.append(name)
                full_reads.append(name)
                if name=="night.bmp" and calls.count("night.bmp")>1:
                    return images["day"]
                return read(path,*args,**kwargs)
            def streamed(folder,obj,phase,suffix,check=None):
                calls.append(phase+suffix)
                return stream(folder,obj,phase,suffix,check)
            with patch.object(library,"read_bounded",side_effect=changed), patch.object(
                    library,"verify_image_stream",side_effect=streamed):
                self.assertEqual(activation_bitmap(root,ident,"night"),images["night"])
            self.assertEqual(calls.count("night.bmp"),1)
            self.assertEqual(len(calls),14)  # one full pass plus final manifest recheck
            self.assertCountEqual(calls,["manifest.json"]*2+
                                  [p+s for p in PHASES for s in (".bmp",".original")])
            self.assertEqual(full_reads,["manifest.json","night.bmp","manifest.json"])
            (root/"themes"/ident/"day.original").write_bytes(b"broken")
            with self.assertRaises(ValueError):
                activation_bitmap(root,ident,"night")

    def test_native_and_fit_use_snapshot_even_if_source_changes_after_validation(self):
        from dataclasses import replace
        from shiftme import wallpaper_engine
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); ident,images,state=self.fixture(root)
            path=root/"themes"/ident/"night.bmp"
            calls=[]
            display=DisplayAdapter(root,calls.append,lambda:(64,48))
            original=wallpaper_engine.activation_bitmap
            def change_after_verify(*args,**kwargs):
                raw=original(*args,**kwargs)
                path.write_bytes(images["day"])
                return raw
            with patch.object(wallpaper_engine,"activation_bitmap",side_effect=change_after_verify):
                apply_request(root,display,None,ApplyRequest(state,"night",state),MutationGate())
            self.assertEqual(calls[-1].read_bytes(),images["night"])
            self.assertEqual(calls[-1].parent.name,"verified")
            self.assertEqual(calls[-1].name,hashlib.sha256(images["night"]).hexdigest()+".bmp")
            self.assertEqual(path.read_bytes(),images["day"])
            with self.assertRaises(ValueError):
                apply_request(root,display,None,ApplyRequest(state,"night",state),MutationGate())
            self.assertEqual(len(calls),1)
            path.write_bytes(images["night"])
            fit=replace(state,display_mode="fit")
            with patch.object(wallpaper_engine,"activation_bitmap",side_effect=change_after_verify):
                apply_request(root,display,None,ApplyRequest(fit,"night",state,(64,48)),MutationGate())
            self.assertEqual(calls[-1].read_bytes(),render(images["night"],(64,48),"fit"))

    def test_existing_hash_named_unknown_bytes_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); raw=scene("night",32,18); calls=[]
            cache=root/"generated"/"verified"; cache.mkdir(parents=True)
            target=cache/(hashlib.sha256(raw).hexdigest()+".bmp")
            target.write_bytes(b"preserve unknown bytes")
            display=DisplayAdapter(root,calls.append,lambda:(64,48))
            with self.assertRaises((OSError,ValueError)):
                display.apply_bitmap(raw,"system")
            self.assertEqual(target.read_bytes(),b"preserve unknown bytes")
            self.assertEqual(calls,[])

    def test_cancelled_snapshot_does_not_hold_profile_write_lock(self):
        from dataclasses import replace
        from threading import Event
        from time import monotonic,sleep
        from shiftme import library
        from shiftme.wallpaper_engine import JobSlot
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); ident,images,state=self.fixture(root)
            active=replace(state,automatic=True)
            save_settings(root,active,expected=state)
            entered=Event(); release=Event(); calls=[]
            display=DisplayAdapter(root,calls.append,lambda:(64,48))
            read=library.verified_image
            def block(*args,**kwargs):
                if not entered.is_set():
                    entered.set()
                    if not release.wait(5): raise RuntimeError("fixture timeout")
                return read(*args,**kwargs)
            slot=JobSlot()
            try:
                with patch.object(library,"verified_image",side_effect=block):
                    slot.submit(lambda gate:apply_request(root,display,None,ApplyRequest(active,"night",active),gate))
                    self.assertTrue(entered.wait(5))
                    self.assertTrue(slot.cancel())
                    save_settings(root,state,expected=active)
                    release.set()
                    result=None; deadline=monotonic()+5
                    while result is None and monotonic()<deadline:
                        result=slot.poll()
                        sleep(.01)
                    self.assertIsNotNone(result)
                    self.assertTrue(result.cancelled)
                    self.assertFalse(result.mutated)
                self.assertEqual(calls,[])
            finally:
                release.set()
                if slot.busy:
                    slot.cancel()
                    slot.thread.join()
                    slot.poll()

    def test_racing_existing_target_is_not_replaced(self):
        from shiftme import render_cache
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); raw=scene("night",32,18); calls=[]
            publish=render_cache.publish_new
            def collide(staged,target):
                target.write_bytes(b"racing file preserved")
                return publish(staged,target)
            display=DisplayAdapter(root,calls.append,lambda:(64,48))
            with patch.object(render_cache,"publish_new",side_effect=collide):
                with self.assertRaises(FileExistsError):
                    display.apply_bitmap(raw,"system")
            cache=root/"generated"/"verified"
            self.assertEqual([x.read_bytes() for x in cache.iterdir()],[b"racing file preserved"])
            self.assertEqual(calls,[])

    def test_remote_readback_never_calls_filesystem(self):
        with patch("shiftme.windows.os.path.samefile",side_effect=AssertionError("remote filesystem access")):
            for value in (r"\\server\share\image.bmp","//server/share/image.bmp",
                          r"\\?\UNC\server\share\image.bmp",r"\\.\PhysicalDrive0"):
                self.assertFalse(wallpaper_matches(Path("local.bmp"),value))
