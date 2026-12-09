import tempfile
import unittest
from pathlib import Path
from PIL import Image
from shiftme.product_brand import product_image,write_ico,ICON_SIZES,product_root

class HorizonIdentity(unittest.TestCase):
    def test_canonical_raster_and_transparency(self):
        image=product_image()
        self.assertEqual(image.size,(256,256))
        self.assertEqual(image.mode,"RGBA")
        self.assertEqual(image.getpixel((0,0))[3],0)
        self.assertEqual(image.getpixel((128,128))[3],255)

    def test_multiresolution_windows_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=write_ico(Path(tmp)/"ShiftMe.ico")
            with Image.open(path) as image:
                self.assertEqual(image.format,"ICO")
                self.assertEqual(image.ico.sizes(),{(n,n) for n in ICON_SIZES})
                for n in ICON_SIZES:
                    frame=image.ico.getimage((n,n)).convert("RGBA")
                    self.assertLessEqual(frame.getpixel((0,0))[3],2)  # subpixel Lanczos antialiasing
                    self.assertIsNotNone(frame.getbbox())

    def test_tampered_product_raster_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"horizon.svg").write_bytes((product_root()/"horizon.svg").read_bytes())
            (root/"horizon.png").write_bytes(b"not canonical")
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                product_image(root=root)
