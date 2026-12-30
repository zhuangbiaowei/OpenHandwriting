import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from test_datasets import bundle, picture
from tools.pilot import audit


class PilotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.plan = {"en":dict(target=1,reference=dict(pages=[["Hi"]]),test=dict(pages=[["Hello"]]))}
        self.roster = [dict(slot="en01",language="en",writer_id="W1",consent_ref="C1",approved="yes")]

    def page(self, name, split, text, width=100, **overrides):
        row = dict(version="0.1.0",sample_id=name,page_id=name,writer_id="W1",language="en",
                   scripts=["Latn"],style="pen",granularity="page",text=text,source="scan",
                   image=name+".png",region_px=[0,0,width,80],reviewed=True,consent_ref="C1",split=split)
        path = self.folder/(name+".zip")
        path.write_bytes(bundle([row|overrides],{row["image"]:picture(width,80)}))
        return path

    def test_missing_and_complete(self):
        a = self.page("a","reference","Hi")
        b = self.page("b","test","Hello",120)
        self.assertEqual(audit(self.plan,self.roster,[a])["en"]["missing"],{"en01":{"test":1}})
        self.assertEqual(audit(self.plan,self.roster,[a,b])["en"]["complete"],1)

    def test_leakage_and_consent(self):
        a = self.page("a","reference","Hi")
        for b in [self.page("b","test","Hello"),self.page("c","test","Hi",120),
                  self.page("d","train","Hello",120),self.page("e","test","Hello",120,consent_ref="C2"),
                  self.page("f","test","Hello",120,writer_id="synthetic-en")]:
            with self.assertRaises(ValueError):
                audit(self.plan,self.roster,[a,b])
