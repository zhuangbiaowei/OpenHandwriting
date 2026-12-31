import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


@unittest.skipUnless(importlib.util.find_spec("torch"), "optional torch")
class FontPersonalTest(unittest.TestCase):
    def test_exclusion(self):
        from font_personal import split
        labels = "天地玄黄宇宙洪荒日月盈昃辰宿列张寒来暑往秋收冬藏闰余成岁"
        train = split(labels, "天地", "甲乙", 19)
        self.assertEqual(train, split(labels[::-1], "天地", "甲乙", 19))
        self.assertFalse(set(train) & set("天地甲乙"))
        self.assertFalse(set(train[:8]) & set(train[8:24]))

    def test_bad_split(self):
        from font_personal import split
        for held, novel in [("日", "春"), ("木", "日"), ("木", "风")]:
            with self.assertRaises(ValueError):
                split("日月", held, novel, 19)


if __name__ == "__main__":
    unittest.main()
