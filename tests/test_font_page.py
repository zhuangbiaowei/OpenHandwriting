import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from font_page import page


class Page(unittest.TestCase):
    def test_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            Image.new("L", (96, 96), 0).save(path/"甲.png")
            image = page(path, "甲，/甲。")
            manual = page(path, "乙", {"乙": path / "甲.png"})
            self.assertEqual(manual.getpixel((100, 100)), (23, 40, 53))
            self.assertEqual(image.getpixel((100, 100)), (23, 40, 53))
            self.assertEqual(image.getpixel((100, 244)), (23, 40, 53))
            with self.assertRaises(FileNotFoundError):
                page(path, "乙")
            with self.assertRaises(ValueError):
                page(path, "/甲")
