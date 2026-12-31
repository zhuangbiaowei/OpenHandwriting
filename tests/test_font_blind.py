import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


@unittest.skipUnless(importlib.util.find_spec("numpy"), "optional numpy")
class Ballot(unittest.TestCase):
    def test_standalone(self):
        from font_blind import build
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root/"run.json").write_text(json.dumps({"refs": ["甲","乙"], "held": "木"}))
            tile = Image.new("L", (32,32), 255)
            ImageDraw.Draw(tile).line((2,2,25,25), 0, 3)
            tile.save(root/"木.png")
            for name in ("single0","single1","mean","tuned"):
                (root/name).mkdir()
                tile.save(root/name/"木.png")
            html, scores = build(root, root, False, 21)
            self.assertEqual(html.count("data:image/png"), 5)
            self.assertNotIn("https://", html)
            self.assertAlmostEqual(scores["木"]["mean"], 1)


if __name__ == "__main__":
    unittest.main()
