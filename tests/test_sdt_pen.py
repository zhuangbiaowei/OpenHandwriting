import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


@unittest.skipUnless(importlib.util.find_spec("scipy"), "optional scipy")
class PenTest(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.seq = np.array([[0, 0, 1, 0, 0], [0, 1, 1, 0, 0],
                            [1, -1, 1, 0, 0], [0, 1, 0, 1, 0], [0, 0, 0, 0, 1]], float)
        self.logits = np.array([[4, 0, 0], [2, 0, 0], [3, 0, 0], [0, 1, 0], [0, 0, 1]])

    def test_final_lift_excluded(self):
        from sdt_pen import metrics
        self.assertEqual(metrics(self.seq), dict(lifts=0, connected_fraction=1))

    def test_pen_gap(self):
        from sdt_pen import metrics, relabel, components, render
        from PIL import ImageOps
        from numpy.testing import assert_array_equal
        changed = relabel(self.seq, self.logits, 5)
        self.assertEqual(metrics(changed)["lifts"], 1)
        self.assertEqual(components(ImageOps.invert(render(changed))), 2)
        assert_array_equal(changed[:, :2], self.seq[:, :2])
        assert_array_equal(changed[-2:], self.seq[-2:])
        assert_array_equal(relabel(self.seq, self.logits, 0), self.seq)

    def test_missing_end(self):
        from sdt_pen import length
        with self.assertRaises(ValueError):
            length(self.seq[:-1])


if __name__ == "__main__":
    unittest.main()
