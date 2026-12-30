import json
import sqlite3
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image
from test_backend import running_client
from tools.validate import ROOT, errors

IMPORT = "/api/writers/datasets/import"
HEAD = {"Content-Type":"application/octet-stream"}


def picture(w=600,h=200):
    buf = BytesIO()
    Image.new("RGB",(w,h),"white").save(buf,"PNG")
    return buf.getvalue()


def bundle(rows,assets):
    buf = BytesIO()
    with ZipFile(buf,"w") as z:
        z.writestr("manifest.jsonl", "".join(json.dumps(r)+"\n" for r in rows))
        for key, data in assets.items():
            z.writestr(key,data)
    return buf.getvalue()


def unpack_zip(data):
    with ZipFile(BytesIO(data)) as z:
        lines = z.read("manifest.jsonl").decode().splitlines()
        assert not list(errors(lines))
        return list(map(json.loads,lines)), {n:z.read(n) for n in z.namelist() if n.startswith("images/")}


class DatasetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.client=await self.enterAsyncContext(running_client(self.tmp.name))
        self.rows=[json.loads(s) for s in (ROOT/"examples/samples.jsonl").read_text().splitlines()]
        self.assets={r["image"]:picture() for r in self.rows if "image" in r}
        self.raw=bundle(self.rows,self.assets)
        self.ink=next(r for r in self.rows if r["source"]=="canvas" and r["granularity"]=="page")

    async def receive(self,raw,commit=True):
        return await self.client.post(IMPORT+"?commit="+str(commit),headers=HEAD,content=raw)

    async def export(self,client,url,**options):
        check=await client.post(url+"/dataset",json=options)
        self.assertEqual(check.status_code,200,check.text)
        meta=check.json()
        self.assertIn("token",meta)
        result=await client.post(url+"/dataset",json=options|{"token":meta["token"]})
        self.assertEqual(result.status_code,200)
        return result.content

    async def test_five_language_manifest(self):
        report=await self.receive(self.raw,False)
        self.assertEqual(report.status_code,200,report.text)
        self.assertEqual(report.json()["samples"],len(self.rows))
        self.assertEqual((await self.client.get("/api/writers")).json(),[])
        result=await self.receive(self.raw)
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["profiles"],5)
        self.assertEqual((await self.receive(self.raw)).status_code,409)
        recovered={}
        for writer in (await self.client.get("/api/writers")).json():
            url="/api/writers/"+writer["writer_id"]+"/profiles"
            profile,=(await self.client.get(url)).json()
            data=await self.export(self.client,url+"/"+profile["profile_id"])
            rows,assets=unpack_zip(data)
            for r in rows:
                original=next(item for item in self.rows if item["sample_id"]==r["sample_id"])
                if "image" in r:
                    self.assertEqual(assets[r["image"]],self.assets[original["image"]])
                    r["image"]=original["image"]
                recovered[r["sample_id"]]=r
        self.assertEqual(recovered,{r["sample_id"]:r for r in self.rows})

    async def test_mixed_profile_roundtrip(self):
        c=self.client
        w=(await c.post("/api/writers",json={"name":"private-name"})).json()["writer_id"]
        path="/api/writers/"+w+"/profiles"
        p=(await c.post(path,json={"language":"ja","style":"daily"})).json()["profile_id"]
        url=path+"/"+p
        image=picture(120,80)
        item=await c.post(url+"/originals?source=photo",headers={"X-Filename":"private.png"},content=image)
        oid=item.json()["id"]
        base=url+"/originals/"+oid
        seg=await c.put(base+"/segments",json={"revision":0,"settings":{"angle":90},
            "crop":[1,1,78,100],"regions":[{"id":"abc","kind":"line","box":[4,6,50,70]}]})
        for target in ["page","r-abc"]:
            self.assertEqual((await c.put(base+"/annotations/"+target,json={
                "text":"い","status":"confirmed","revision":0,"segment_revision":1})).status_code,200)
        item=await c.post(url+"/ink",json={"text":"a","consent_ref":"self","scripts":["Latn"],
            "trajectory":[[{"x":10,"y":20,"t_ms":0,"pressure":0.75,"tilt_x":-20}]],"devices":["pen"]})
        ink=url+"/ink/"+item.json()["id"]
        await c.put(ink+"/annotations/page",json={"text":"あ","status":"confirmed",
            "revision":0,"segment_revision":0})
        report=(await c.post(url+"/dataset",json={})).json()
        self.assertEqual((report["pages"],len(report["skipped"])),(1,1))
        package=await self.export(c,url,consent="self",split="reference")
        records,assets=unpack_zip(package)
        self.assertEqual(len(records),3)
        self.assertEqual(list(assets.values()),[image])
        with TemporaryDirectory() as folder:
            async with running_client(folder) as fresh:
                result=await fresh.post(IMPORT+"?commit=true",headers=HEAD,content=package)
                self.assertEqual(result.status_code,200,result.text)
                newpath=path+"/"+(await fresh.get(path)).json()[0]["profile_id"]
                restored=newpath+"/originals/"+oid
                self.assertEqual((await fresh.get(restored)).content,image)
                self.assertEqual((await fresh.get(restored+"/segments")).json()["region_px"],seg.json()["region_px"])
                self.assertEqual((await fresh.get(ink.replace(url,newpath))).json()["devices"],["pen"])
                self.assertEqual(unpack_zip(await self.export(fresh,newpath)),(records,assets))
        await c.put(base+"/annotations/page",json={"text":"","status":"excluded","note":"private",
            "revision":1,"segment_revision":1})
        res=await c.post(url+"/dataset",json={"consent":"self","token":report["token"]+"x"})
        self.assertEqual(res.status_code,409)
        self.assertEqual((await c.post(url+"/dataset",json={"consent":"self"})).json()["pages"],1)

    async def test_bad_data_rolls_back(self):
        missing=bundle(self.rows,{})
        bad=bundle(self.rows,self.assets|{list(self.assets)[-1]:picture(2,2)})
        for raw in [missing,bad,b"PKbroken",b"{}",bundle(self.rows,self.assets|{"../x.png":b"x"}),
                    bundle(self.rows+[self.rows[0]],self.assets)]:
            self.assertEqual((await self.receive(raw)).status_code,422)
            self.assertEqual((await self.client.get("/api/writers")).json(),[])

    async def test_jsonl_and_split_isolation(self):
        raw=json.dumps(self.ink).encode()
        self.assertEqual((await self.receive(raw)).status_code,200)
        second=self.ink|dict(sample_id="other",page_id="other",split="train")
        self.assertEqual((await self.receive(json.dumps(second).encode())).status_code,409)
        self.assertEqual((await self.client.post(IMPORT,content=raw)).status_code,415)

    async def test_upgrade(self):
        with closing(sqlite3.connect(Path(self.tmp.name)/"studio.sqlite3")) as db, db:
            db.execute("DROP TABLE dataset_meta")
            db.execute("UPDATE studio_meta SET value='6' WHERE key='db_version'")
        async with running_client(self.tmp.name) as fresh:
            r=await fresh.post(IMPORT,headers=HEAD,content=self.raw)
            self.assertEqual(r.status_code,200,r.text)

    async def test_inventory_tags_held_out_pages(self):
        row = dict(self.ink,split="test",reviewed=True)
        result = await self.receive(json.dumps(row).encode())
        self.assertEqual(result.status_code,200,result.text)
        path = "/api/writers/"+row["writer_id"]+"/profiles"
        pid = (await self.client.get(path)).json()[0]["profile_id"]
        item, = (await self.client.get(path+"/"+pid+"/samples")).json()
        self.assertEqual(item["split"],"test")
