import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


@unittest.skipUnless(importlib.util.find_spec("numpy"), "requires numpy")
class Personal(unittest.TestCase):
    def test_nested(self):
        from sdt_refs import references
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for c in "春风吹绿江南雨夜":
                img = Image.new("L", (30, 50), 255)
                ImageDraw.Draw(img).line((1, 1, 15, 35), 0, 3)
                img.save(root / (c + ".png"))
            small, large = [references(root, "春风", n, 19) for n in (2, 6)]
            self.assertEqual([v["label"] for v in small], [v["label"] for v in large[:2]])
            self.assertEqual(set(v["label"] for v in large), set("吹绿江南雨夜"))
            self.assertEqual(small[0]["img"].shape, (64, 64))
            with self.assertRaises(ValueError):
                references(root, "春风", 7, 19)

    def test_overlap(self):
        from sdt_compare import overlap
        img = Image.new("L", (64, 64))
        ImageDraw.Draw(img).line((5, 5, 50, 50), 255, 3)
        self.assertAlmostEqual(overlap(img, img), 1)
        self.assertLess(overlap(img, img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)), .5)
        with self.assertRaises(ValueError):
            overlap(img, Image.new("L", (10, 10)))


if __name__ == "__main__":
    unittest.main()
