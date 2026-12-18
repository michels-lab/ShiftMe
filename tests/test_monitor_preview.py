from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from PIL import Image
from shiftme.monitor_preview import monitor_sheet,panels
from shiftme.monitor_wallpaper import Monitor
from shiftme.wallpaper_engine import MutationGate,OperationCancelled,PreviewRequest,render_preview
from shiftme.core import PHASES


class MonitorPreviewTests(TestCase):
    def setUp(self):
        self.rows=(Monitor("a",(-1920,0,0,1080)),Monitor("b",(0,0,1080,1920)))
        buf=BytesIO()
        Image.new("RGB",(160,90),"#fe8801").save(buf,"BMP")
        self.data=buf.getvalue()

    def test_real_fit_bars_and_fill_crop_on_portrait(self):
        for mode in ("fit_all","fill_all"):
            raw=monitor_sheet(self.data,mode,200,lambda:self.rows,MutationGate())
            with Image.open(BytesIO(raw)) as result:
                self.assertEqual(result.size,(560,200))
                for number,_,box,(x,y),(w,h) in panels(self.rows,200):
                    self.assertEqual(result.getpixel((x+w//2,y+h//2)),(254,136,1))
                    edge=result.getpixel((x+w//2,y+2))
                    self.assertEqual(edge,(0,0,0) if number==2 and mode=="fit_all" else (254,136,1))

    def test_one_to_eight_outputs_at_both_window_sizes(self):
        for n in range(1,9):
            rows=[Monitor(str(i),(0,0,32768 if i%2 else 1,1 if i%2 else 32768)) for i in range(n)]
            for height in (130,285):
                boxes=[]
                for _,_,box,(x,y),(w,h) in panels(rows,height):
                    l,t,r,b=box
                    self.assertTrue(0<=l<x<x+w<=r<560)
                    self.assertTrue(0<=t<y<y+h<=b-18<height)
                    self.assertTrue(all(r<a or c<l or b<d or e<t for a,d,c,e in boxes))
                    boxes.append(box)
                self.assertEqual(len(boxes),n)

    def test_all_six_phases_without_cache_or_primary_probe(self):
        with TemporaryDirectory() as tmp,patch("shiftme.wallpaper_engine.primary_display_size",side_effect=AssertionError):
            root=Path(tmp)/"empty"
            images=set()
            for phase in PHASES:
                request=PreviewRequest("horizon",phase,"fill_all",None,130,lambda:self.rows)
                images.add(render_preview(root,request,MutationGate()))
            self.assertEqual(len(images),6)
            self.assertFalse(root.exists())

    def test_small_well_fits_multi_monitor_sheet_without_clipping(self):
        with TemporaryDirectory() as tmp:
            req=PreviewRequest("horizon","dawn","fit_all",None,92,lambda:self.rows,270)
            result=render_preview(Path(tmp),req,MutationGate())
            with Image.open(BytesIO(result)) as img:
                self.assertLessEqual(img.width,270)
                self.assertLessEqual(img.height,92)
                self.assertGreater(img.width,80)

    def test_disconnected_output_never_publishes_stale_preview(self):
        states=iter([self.rows,self.rows[:1]])
        with self.assertRaisesRegex(ValueError,"cambiaron"):
            monitor_sheet(self.data,"fit_all",130,lambda:next(states),MutationGate())

    def test_cancel_during_probe_aborts_before_render(self):
        gate=MutationGate()
        def probe():
            gate.cancel()
            return self.rows
        with self.assertRaises(OperationCancelled),patch("shiftme.monitor_preview.adapt_rgb",side_effect=AssertionError):
            monitor_sheet(self.data,"fit_all",130,probe,gate)

    def test_no_fabricated_monitor_when_backend_missing(self):
        with self.assertRaisesRegex(ValueError,"consultar"):
            monitor_sheet(self.data,"fit_all",130,None,MutationGate())
