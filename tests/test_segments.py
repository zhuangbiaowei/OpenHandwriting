import sqlite3
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from backend.segments import geometry
from test_backend import running_client


class SegmentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        self.client = await self.enterAsyncContext(running_client(self.folder))
        writer = await self.client.post("/api/writers", json={"name": "Test"})
        self.profiles = "/api/writers/" + writer.json()["writer_id"] + "/profiles"
        profile = await self.client.post(self.profiles, json={"language": "ja", "style": "test"})
        image = Image.new("RGB", (120, 80), "white")
        image.paste("black", (10, 20, 40, 30))
        out = BytesIO()
        image.save(out, "PNG")
        self.raw = out.getvalue()
        url = self.profiles + "/" + profile.json()["profile_id"] + "/originals"
        item = await self.client.post(url+"?source=scan", content=self.raw,
                                      headers={"X-Filename": "test.png"})
        self.url = url + "/" + item.json()["id"]
        self.path = self.url + "/segments"
        self.recipe = dict(revision=0, settings={"angle":90}, crop=[40,5,70,60], regions=[
            dict(id="a", kind="line", box=[45,8,65,45]),
            dict(id="b", kind="character", parent="a", box=[50,10,60,40])])

    async def test_rotated_crop_and_original(self):
        result = (await self.client.put(self.path, json=self.recipe)).json()
        self.assertEqual(result["size"], [80,120])
        self.assertEqual(result["crop_px"], [5,10,60,40])
        self.assertEqual(result["region_px"]["b"], [10,20,40,30])
        async with running_client(self.folder) as client:
            self.assertEqual((await client.get(self.path)).json(), result)
            page = Image.open(BytesIO((await client.get(self.path+"/png")).content))
            self.assertEqual(page.size, (30,55))
            cut = Image.open(BytesIO((await client.get(self.path+"/png?region=b")).content))
            self.assertEqual(cut.size, (10,30))
            self.assertIsNone(cut.getbbox())
            self.assertEqual((await client.get(self.url)).content, self.raw)

    async def test_exif_inverse_all_orientations(self):
        for orientation in range(1,9):
            img = Image.new("L",(120,80))
            img.paste(255,(12,23,34,45))
            img.getexif()[274] = orientation
            for angle in (0,90,180,270):
                size, _, project = geometry(img, angle)
                rotated = ImageOps.exif_transpose(img).rotate(-angle, expand=True)
                self.assertEqual(size,rotated.size)
                self.assertEqual(project(rotated.getbbox()),[12,23,34,45])

    async def test_filters_and_deskew(self):
        r = await self.client.post(self.path+"/preview",json={
            "angle":-2.5,"mode":"binary","denoise":True,"contrast":True,"threshold":120})
        img = Image.open(BytesIO(r.content))
        self.assertEqual(img.mode,"L")
        self.assertEqual(set(img.tobytes()),{0,255})
        self.assertGreater(img.width,120)
        self.assertEqual((await self.client.get(self.path)).json()["recipe"]["revision"],0)

    async def test_parent_and_bounds(self):
        a,b = self.recipe["regions"]
        for change in [{"parent":"missing"},{"box":[45,5,60,35]},{"box":[50,30,50,40]},
                       {"kind":"line"},{"id":"a"}]:
            res = await self.client.put(self.path,json=self.recipe | {"regions":[a,b | change]})
            self.assertEqual(res.status_code,422)
        for box in ([-1,1,80,90],[0,0,90,120],[0,0,40,30]):
            self.assertEqual((await self.client.put(self.path,json=self.recipe|{"crop":box})).status_code,422)

    async def test_conflicts_and_delete(self):
        await self.client.put(self.path,json=self.recipe)
        self.assertEqual((await self.client.put(self.path,json=self.recipe)).status_code,409)
        self.assertEqual((await self.client.delete(self.url)).status_code,409)
        self.assertEqual((await self.client.delete(self.path+"?revision=0")).status_code,409)
        self.assertEqual((await self.client.delete(self.path+"?revision=1")).status_code,204)
        self.assertEqual((await self.client.get(self.url)).content,self.raw)

    async def test_wrong_owner(self):
        wrong = self.path.replace(self.path.split("/")[3],"other")
        self.assertEqual((await self.client.get(wrong)).status_code,404)
        self.assertEqual((await self.client.put(wrong,json=self.recipe)).status_code,404)
        self.assertEqual((await self.client.get(wrong+"/png")).status_code,404)

    async def test_v4_migration(self):
        with closing(sqlite3.connect(Path(self.folder)/"studio.sqlite3")) as db, db:
            db.execute("DROP TABLE dataset_meta")
            db.execute("DROP TABLE annotations")
            db.execute("DROP TABLE segments")
            db.execute("UPDATE studio_meta SET value='4' WHERE key='db_version'")
        async with running_client(self.folder) as client:
            self.assertEqual((await client.get(self.url)).content,self.raw)
            self.assertEqual((await client.get(self.path)).status_code,200)

    async def test_suggest_layout_read_only(self):
        url = self.path+"/suggest?revision=0&layout=true"
        res = await self.client.post(url,json=dict(revision=0,settings={},crop=[5,10,60,50],regions=[]))
        self.assertEqual(res.status_code,200,res.text)
        self.assertEqual(res.json()["lines"][0]["box"],[8,19,42,31])
        self.assertEqual((await self.client.get(self.path)).json()["recipe"]["regions"],[])
        self.assertEqual((await self.client.post(self.path+"/suggest?revision=1")).status_code,409)
        self.assertEqual((await self.client.post(url+"&region=bad")).status_code,404)

    async def test_suggest_region_language(self):
        from unittest.mock import patch
        from subprocess import CompletedProcess
        await self.client.put(self.path,json=self.recipe)
        url = self.path+"/suggest?revision=1&region=a"
        raw = "5\t1\t1\t1\t1\t1\t1\t2\t8\t7\t94.5\t朝\n".encode()
        with patch("backend.ocr.subprocess.run",return_value=CompletedProcess([],0,raw)) as run:
            r = await self.client.post(url)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["lines"],[dict(box=[46,10,54,17],confidence=94.5,text="朝")])
            self.assertIn("jpn",run.call_args.args[0])
            self.assertEqual(Image.open(BytesIO(run.call_args.kwargs["input"])).size,(20,37))
        with patch("backend.ocr.subprocess.run",side_effect=FileNotFoundError):
            self.assertEqual((await self.client.post(url)).status_code,503)
