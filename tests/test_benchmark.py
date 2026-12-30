import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.benchmark import compare, errors, lock, read, run, score


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.page=dict(version="0.1.0",sample_id="p",page_id="p",writer_id="person",language="zh-CN",
            scripts=["Hani"],style="pen",granularity="page",region_px=[0,0,120,120],text="一",
            source="canvas",reviewed=True,split="reference",consent_ref="demo",
            trajectory=[[dict(x=1,y=10,t_ms=0),dict(x=110,y=10,t_ms=30)]])
        self.raw=json.dumps(self.page).encode()
        self.case=dict(id="a",writer_id="person",language="zh-CN",style="pen",text="一一")

    def test_lock_guards(self):
        for split in ["test","train","pending"]:
            with self.assertRaises(ValueError):
                lock(json.dumps(dict(self.page,split=split)).encode(),[self.case],[0])
        for choices in [[self.case]*2,[dict(self.case,style="wrong")]]:
            with self.assertRaises(ValueError):
                lock(self.raw,choices,[0])
        spec=lock(self.raw,[self.case],[0])
        spec["seeds"]=[1]
        with self.assertRaises(ValueError):
            run(self.raw,spec,Path("unused"))

    def test_grapheme_scores(self):
        self.assertEqual(errors("が","が")["edits"],0)
        self.assertEqual(errors("ab","ac")["substitutions"],1)
        self.assertEqual(errors("a b","ab")["deletions"],1)
        self.assertEqual(errors("a","a!")["insertions"],1)
        self.assertEqual(errors("بَ","")["deletions"],1)

    def test_replay_and_scoring(self):
        cases=[self.case,dict(self.case,id="missing",text="一二")]
        spec=lock(self.raw,cases,[0,1])
        with TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a",Path(tmp)/"b"
            run(self.raw,spec,a)
            run(self.raw,spec,b)
            self.assertEqual(compare(a,b)["changes"],[])
            summary=read(a/"report.json")["summary"][0]
            self.assertEqual(summary["failures"],{"missing":2})
            self.assertEqual(summary["unit_match"],0.75)
            self.assertIsNone(summary["cer"])
            review=a/"review.json"
            review.write_text(json.dumps({"page-00001.png":"一","page-00002.png":"一一"}))
            marked=score(a)["summary"][0]
            self.assertEqual(marked["cer"],0.25)
            self.assertEqual(marked["verified_exact"],1)
            with self.assertRaises(FileExistsError):
                run(self.raw,spec,a)
            (a/"page-00001.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                compare(a,b)

    def test_region_ids_survive_fresh_databases(self):
        from test_datasets import bundle, picture
        from io import BytesIO
        from PIL import Image
        pic=Image.open(BytesIO(picture(120,120)))
        pic.paste("black",(10,10,60,20))
        buf=BytesIO()
        pic.save(buf,"PNG")
        page=dict(self.page,source="scan",image="a.png",text="一二")
        del page["trajectory"]
        child=dict(page,sample_id="child",parent_id="p",granularity="character",
                   text="一",region_px=[0,0,70,40])
        raw=bundle([page,child],{"a.png":buf.getvalue()})
        spec=lock(raw,[self.case],[0])
        with TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a",Path(tmp)/"b"
            rows=run(raw,spec,a)
            self.assertEqual(rows[0]["trace"][0]["sample_id"],"child")
            run(raw,spec,b)
            self.assertEqual(compare(a,b)["changes"],[])
