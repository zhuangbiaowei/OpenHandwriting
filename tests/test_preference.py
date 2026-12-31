import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))


@unittest.skipUnless(importlib.util.find_spec("scipy"), "optional scipy")
class PreferenceTest(unittest.TestCase):
    def test_no_target_pixels_in_features(self):
        from PIL import Image, ImageDraw
        from preference import build, METHODS
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            old=root/"old"
            old.mkdir()
            chars="".join(chr(0x4e20+i) for i in range(30))
            (root/"run.json").write_text(json.dumps(dict(held=chars,refs=["山"],training=[])))
            (old/"run.json").write_text(json.dumps(dict(held="甲",refs=["山","水"])))
            (old/"OH-021.html").write_text('const key=[["单字 · 山","单字 · 水","八字融合","融合＋微调"]]',encoding="utf-8")
            pic=Image.new("L",(96,96),255)
            ImageDraw.Draw(pic).line((8,8,80,80),0,5)
            for method in METHODS:
                (old/method).mkdir()
                (root/method).mkdir()
                pic.save(old/method/"甲.png")
                for c in chars:
                    pic.save(root/method/(c+".png"))
                    pic.save(root/(c+".png"))
            a=build(root,root,old,"C",False,22)
            self.assertEqual(a["prior"][0]["options"][2]["method"],"mean")
            pic.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(root/(chars[0]+".png"))
            b=build(root,root,old,"C",False,22)
            self.assertNotEqual(a["id"],b["id"])
            self.assertEqual(a["rows"][0]["options"],b["rows"][0]["options"])
            from preference_pick import pick
            from preference import FEATURES
            weights = [float(k == "mean") for k in FEATURES]
            ranker = {"features": FEATURES, "model": {"final": weights}}
            chosen = pick(root, ranker, chars[0], root/"selected")
            self.assertEqual(chosen[chars[0]]["method"], "mean")
            with self.assertRaises(ValueError):
                build(root,root,old,"X",False,22)
