import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from quality import inspect, run


class Quality(unittest.TestCase):
    def setUp(self):
        self.blank = Image.new("L", (96, 96), 255)
        self.ref = self.blank.copy()
        for x in (12, 48, 84):
            ImageDraw.Draw(self.ref).line((x, 10, x, 86), 0, 4)

    def test_flags(self):
        self.assertEqual(inspect(self.ref, self.ref)["flags"], [])
        self.assertIn("missing", inspect(self.blank, self.ref)["flags"])
        faint = Image.blend(self.ref, self.blank, .5)
        self.assertIn("faint", inspect(faint, self.ref)["flags"])
        joined = self.ref.copy()
        ImageDraw.Draw(joined).line((10, 48, 86, 48), 0, 7)
        self.assertIn("possible_join", inspect(joined, self.ref)["flags"])
        with self.assertRaises(ValueError):
            inspect(joined, self.blank)

    def trial(self, draw, sweep=False):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            row = run("山", draw, lambda c: self.ref, out, 20, sweep)["山"]
            self.assertTrue((out / "selected/山.png").exists())
            return row

    def test_retry(self):
        row = self.trial(lambda c,n,i: self.ref if i else self.blank)
        self.assertEqual(row["selected"], "s20-r1/山.png")
        self.assertFalse(row["needs_review"])
        self.assertEqual(len(row["candidates"]), 2)

    def test_limit(self):
        row = self.trial(lambda *args: self.blank)
        self.assertTrue(row["needs_review"])
        self.assertEqual(len(set(a["seed"] for a in row["candidates"])), 3)

    def test_sweep(self):
        row = self.trial(lambda c,n,i: self.ref if n == 15 else self.blank, True)
        self.assertEqual([a["steps"] for a in row["candidates"]], [8,15,20,30])
        self.assertEqual(len(set(a["seed"] for a in row["candidates"])), 1)
        self.assertEqual(row["selected"], "s15-r0/山.png")
