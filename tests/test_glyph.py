import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    import numpy as np
except ImportError:
    raise unittest.SkipTest("Install requirements-glyph.txt for OH-017")

from tools.glyph import InkModel, experiment_chars, reference, run, FONT_DIR


class GlyphTests(unittest.TestCase):
    def test_disjoint(self):
        for lang in ("zh-CN","ko"):
            chars=experiment_chars(lang,17)
            self.assertEqual(len(set(chars)),len(chars))
            self.assertFalse(set(chars[:300]) & set(chars[-3000:]))
            self.assertEqual(chars,experiment_chars(lang,17))

    def test_model(self):
        x=np.zeros((64,64),dtype="f")
        x[25:35,10:55]=1
        a=InkModel(5).fit([(x,x)]).predict(x)
        b=InkModel(5).fit([(x,x)]).predict(x)
        np.testing.assert_array_equal(a,b)
        self.assertTrue(np.isfinite(a).all())
        self.assertTrue(0<=a.min()<a.max()<=1)

    def page(self):
        return dict(version="0.1.0",sample_id="p",page_id="p",writer_id="demo",language="zh-CN",
            scripts=["Hani"],style="pen",granularity="page",region_px=[0,0,120,120],text="一",
            source="canvas",reviewed=True,split="reference",consent_ref="demo",
            trajectory=[[dict(x=1,y=10,t_ms=0),dict(x=110,y=10,t_ms=30)]])

    def test_reference_isolation(self):
        raw=json.dumps(self.page()).encode()
        masks,seen=reference(raw,"zh-CN")
        self.assertEqual(set(masks),seen)
        self.assertEqual(seen,{"一"})
        with self.assertRaises(ValueError):
            reference(raw,"ko")
        for split in ["train","test","pending"]:
            with self.assertRaises(ValueError):
                reference(json.dumps(dict(self.page(),split=split)).encode(),"zh-CN")

    @unittest.skipUnless((FONT_DIR/"NotoSansCJK-Regular.ttc").exists(),"requires Noto CJK")
    def test_no_target_truth_in_personal_mode(self):
        with TemporaryDirectory() as folder:
            ref=Path(folder)/"ref.jsonl"
            target=Path(folder)/"targets.txt"
            dest=Path(folder)/"out"
            ref.write_text(json.dumps(self.page()))
            target.write_text("一")
            with self.assertRaises(ValueError):
                run("zh-CN",dest,budgets=[1],archive=ref,targets=target)
            self.assertFalse(dest.exists())
            target.write_text("二三二")
            report=run("zh-CN",dest,budgets=[1],archive=ref,targets=target)
            self.assertEqual(report["targets"],"二三")
            self.assertEqual(report["runs"][0]["generated"],2)
            self.assertIsNone(report["runs"][0]["mae"])
            self.assertEqual(report["recompose_matches"],0)
