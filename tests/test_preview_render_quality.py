"""Preview kernels preserve framing, source bytes and bounded dimensions."""
import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from PIL import Image,ImageDraw
from shiftme.art import preview_ppm,scene
from shiftme.wallpaper_engine import PreviewRequest,MutationGate,OperationCancelled,render_preview
from shiftme.display import framed_preview_ppm,render


def bmp(image):
    buffer=BytesIO()
    image.save(buffer,format="BMP")
    return buffer.getvalue()


class PreviewRenderQuality(TestCase):
    def test_native_decode_preserves_unscaled_pixels_and_odd_bmp_stride(self):
        image=Image.new("RGB",(7,5))
        image.putpixel((0,0),(255,0,0))
        image.putpixel((6,4),(0,0,255))
        original=bmp(image)
        digest=hashlib.sha256(original).digest()
        with Image.open(BytesIO(preview_ppm(original,500,500))) as result:
            self.assertEqual(result.size,image.size)
            self.assertEqual(result.tobytes(),image.tobytes())
        self.assertEqual(hashlib.sha256(original).digest(),digest)

    def test_large_preview_uses_actual_well_and_preserves_display_aspect(self):
        original=bmp(Image.new("RGB",(640,360),"red"))
        for size in ((1200,740),(320,540),(600,200)):
            width,height=size
            for mode in ("fit","fill"):
                with self.subTest(size=size,mode=mode):
                    with Image.open(BytesIO(framed_preview_ppm(original,(1920,1080),mode,width,height))) as image:
                        self.assertLessEqual(image.width,width)
                        self.assertLessEqual(image.height,min(660,height))
                        self.assertAlmostEqual(image.width/image.height,1920/1080,delta=.02)
                        self.assertEqual(image.getpixel((image.width//2,image.height//2)),(255,0,0))
            if width>=1200:
                self.assertGreater(image.width,560)
        # Portrait display, horizontal image: exact framing remains equivalent
        # to the wallpaper path at the same dimensions.
        for mode in ("fit","fill"):
            actual=framed_preview_ppm(original,(1080,1920),mode,250,400)
            with Image.open(BytesIO(actual)) as preview:
                with Image.open(BytesIO(render(original,preview.size,mode))) as applied:
                    self.assertEqual(preview.tobytes(),applied.tobytes())
                self.assertEqual(preview.getpixel((0,0)),(0,0,0) if mode=="fit" else (255,0,0))

    def test_downsample_is_filtered_not_a_single_nearest_checker_pixel(self):
        image=Image.new("RGB",(128,128))
        image.putdata([(255,255,255) if (x+y)%2 else (0,0,0)
                       for y in range(128) for x in range(128)])
        with Image.open(BytesIO(preview_ppm(bmp(image),16,16))) as result:
            self.assertEqual(result.size,(16,16))
            self.assertTrue(all(100<=v<=155 for v in result.getpixel((8,8))))

    def test_large_odd_stride_strip_orientation_and_nondivisible_edges(self):
        image=Image.new("RGB",(2049,1025),"red")
        draw=ImageDraw.Draw(image)
        draw.rectangle((0,0,2048,511),fill="blue")
        draw.rectangle((1024,0,2048,1024),fill="green")
        original=bmp(image)
        # Odd padded BMP rows and partial final strip exercise the exact
        # bottom-up scanline mapping, preserve source aspect and all edges.
        with patch("shiftme.art.Image.open",side_effect=AssertionError("full decode")):
            raw=preview_ppm(original,331,211)
        with Image.open(BytesIO(raw)) as result:
            self.assertEqual(result.size,(331,165))
            self.assertEqual(result.getpixel((10,10)),(0,0,255))
            self.assertEqual(result.getpixel((10,150)),(255,0,0))
            self.assertEqual(result.getpixel((320,150)),(0,128,0))
        # Full source remains byte-for-byte unchanged.
        self.assertEqual(original,bmp(image))

    def test_reject_malformed_and_cancel_after_render_without_profile_writes(self):
        data=scene("night")
        with self.assertRaises(ValueError):
            preview_ppm(data[:-1])
        with self.assertRaises(ValueError):
            preview_ppm(data,0,32)
        gate=MutationGate()
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"unused"
            def render_and_cancel(*args):
                gate.cancel()
                return b"must not publish stale image"
            with patch("shiftme.wallpaper_engine.preview_ppm",side_effect=render_and_cancel):
                with self.assertRaises(OperationCancelled):
                    render_preview(root,PreviewRequest("horizon","night","system",None,350,width=560),gate)
            self.assertFalse(root.exists())
