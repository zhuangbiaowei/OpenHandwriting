import json
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from PIL import Image

from backend.datasets import unpack
from backend.main import create_app
from tools.convert import convert


class Conversion(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.index = self.root/"index"
        Image.new("RGB",(80,60),"white").save(self.root/"page.png")
        (self.root/"text").write_text("سلام\n",encoding="utf8")
        (self.root/"label").write_text(json.dumps({"BBox":[dict(data="한글",x=[1,40],y=[2,50])]}))
        (self.root/"form").write_text("""<form writer-id="007"><handwritten-part>
        <line text="Hi"><word text="Hi"><cmp x="2" y="3" width="30" height="21"/>
        </word></line></handwritten-part></form>""")
        self.gnt = struct.pack("<I2sHH",410,"中".encode("gbk"),20,20)+bytes(400)
        (self.root/"raw").write_bytes(self.gnt+self.gnt[:-1]+bytes([1]))

    def run_case(self, kind, *records):
        self.index.write_text("\n".join(map(json.dumps, records)))
        return convert(kind,self.index,self.root/kind,"agreement-1",1)

    def test_five_sources(self):
        cases = dict(casia=dict(gnt="raw"),iam=dict(xml="form"),khatt=dict(txt="text"),
                     aihub=dict(label="label"),hands=dict(width=50,height=60,text="あ",
                     trajectory=[[dict(x=3,y=4,t_ms=0),dict(x=8,y=9,t_ms=10)]]))
        with TestClient(create_app(self.root/"db")) as client:
            for kind,fields in cases.items():
                count = 2 if kind=="casia" else 1
                self.assertEqual(self.run_case(kind,dict(fields,id="p",writer="007",image="page.png")),(count,count))
                for path in (self.root/kind).glob("*.zip"):
                    raw = path.read_bytes()
                    rows,_,_ = unpack(raw)
                    self.assertEqual(rows[0]["writer_id"],kind+"-007")
                    self.assertTrue(all(not r["reviewed"] and r["split"]=="pending" for r in rows))
                    if kind=="iam":
                        self.assertEqual(rows[2]["parent_id"],rows[1]["sample_id"])
                        self.assertEqual(rows[2]["region_px"],[2,3,32,24])
                    if kind=="hands":
                        self.assertEqual(rows[0]["trajectory"],fields["trajectory"])
                    self.assertEqual(rows[0]["text"],dict(casia="中",iam="Hi",hands="あ",khatt="سلام",aihub="한글")[kind])
                    result = client.post("/api/writers/datasets/import?commit=true",content=raw,
                                         headers={"Content-Type":"application/octet-stream"})
                    self.assertEqual(result.status_code,200,result.text)

    def test_abort(self):
        row = dict(id="p",writer="1",txt="text",image="page.png")
        for bad in [row,dict(row,id="q",writer=None),dict(row,id="q",txt="../text")]:
            with self.assertRaises(ValueError):
                self.run_case("khatt",row,bad)
            self.assertFalse((self.root/"khatt").exists())
        (self.root/"raw").write_bytes(self.gnt+b"x")
        with self.assertRaises(ValueError):
            self.run_case("casia",dict(id="p",writer="1",gnt="raw"))
        self.assertFalse((self.root/"casia").exists())
        (self.root/"raw").write_bytes(self.gnt*2)
        with self.assertRaisesRegex(ValueError, "第 2 包"):
            self.run_case("casia",dict(id="p",writer="1",gnt="raw"))
        self.assertFalse((self.root/"casia").exists())
