"""Pure geometry/filter/letterboxing regression; no desktop required."""
import unittest
from PIL import Image
from region_source import normalize_region, fitted_frame
from region_ui import selection_from_points, live_strip_geometry
from engine import source_request

class RegionTests(unittest.TestCase):
    def test_reverse_drag(self):
        expected=(100,100,400,300,1024,768)
        self.assertEqual(selection_from_points((500,400),(100,100),(1024,768)),expected)
        self.assertEqual(source_request("region",expected),("region","100,100,400,300,1024,768"))

    def test_reject_outside_and_no_control_space(self):
        for region in ((0,0,1024,768,1024,768),(-1,100,400,300,1024,768),
                       (5,40,1000,700,1024,768),(100,100,0,30,1024,768),
                       (100,100,1000,300,1024,768),(100,100,400,300,100,50),
                       "invalid"):
            with self.subTest(region=region):
                with self.assertRaises(RuntimeError):normalize_region(region)

    def test_strip_geometry(self):
        # Above, below, and right-edge clamping. Never cross the ROI.
        for region,expected in [
            ((20,52,964,664,1024,768),(350,36,20,12)),
            ((20,4,964,700,1024,768),(350,36,20,708)),
            ((900,52,100,664,1024,768),(350,36,674,12)),
        ]:
            self.assertEqual(live_strip_geometry(region,350,36),expected)
        for width,height in [(1025,36),(350,45),(0,36),(350,0)]:
            with self.assertRaises(RuntimeError):
                live_strip_geometry((20,52,964,664,1024,768),width,height)

    def test_aspect_ratio_and_no_pixels_outside(self):
        img=Image.new("RGB",(400,300),(0,255,0))
        f=fitted_frame(img)
        self.assertEqual(f.size,(1280,720))
        self.assertEqual(f.getpixel((0,360)),(0,0,0))
        self.assertEqual(f.getpixel((159,360)),(0,0,0))
        self.assertEqual(f.getpixel((160,360)),(0,255,0))
        self.assertEqual(f.getpixel((1119,360)),(0,255,0))
        self.assertEqual(f.getpixel((1120,360)),(0,0,0))

    def test_reject_non_region(self):
        for kind in ("file","web","address","camera"):
            with self.assertRaises(ValueError):source_request(kind,"not a region")

if __name__=="__main__":unittest.main(verbosity=2)
