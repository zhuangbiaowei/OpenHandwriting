import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))


@unittest.skipUnless(importlib.util.find_spec("numpy"), "optional numpy")
class TestStructure(unittest.TestCase):
    def test_ids(self):
        from structure import parts, parse
        self.assertIsNone(parse("⿰木"))
        self.assertIsNone(parse("木木"))
        table = {"沿":parse("⿰氵⿱几口[GK]")}
        self.assertEqual(parts("沿",table),("⿰",{("⿰",0):"水"},{"水","几","口"}))
        self.assertEqual(parse("⿲木木木"),("⿲","木","木","木"))

    def test_same_position(self):
        from structure import selector, parse
        from PIL import Image
        table = {"江":parse("⿰氵工"), "河":parse("⿰氵可"), "泵":parse("⿱石水")}
        choose = selector("江河河泵",table,lambda c:Image.new("L",(30,30),0),2)
        self.assertEqual([r["char"] for r in choose("江")],["河","泵"])
        self.assertTrue(choose("江")[0]["same_slot"])
        self.assertFalse(choose("江")[1]["same_slot"])

    def test_fallback(self):
        from structure import selector
        from PIL import Image
        choose = selector("乙甲",{},lambda c:Image.new("L",(30,30),0),2)
        self.assertEqual([r["char"] for r in choose("山")], sorted("乙甲"))
        with self.assertRaises(ValueError):
            choose("甲")

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional scipy")
    def test_summary(self):
        from structure_compare import summarize
        self.assertIsNone(summarize([]))
        result=summarize([dict(fixed=.2,dynamic=.4),dict(fixed=.6,dynamic=.5)])
        self.assertEqual(result["higher"],1)
        self.assertAlmostEqual(result["change"],.05)
