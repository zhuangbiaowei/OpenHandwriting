import json
import sqlite3
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from test_backend import running_client
from tools.validate import errors


class AnnotationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = TemporaryDirectory()
        self.folder = tmp.name
        self.addCleanup(tmp.cleanup)
        self.client = await self.enterAsyncContext(running_client(self.folder))
        writer = await self.client.post("/api/writers", json={"name": "R"})
        collection = "/api/writers/" + writer.json()["writer_id"] + "/profiles"
        p = await self.client.post(collection, json={"language": "ja", "style": "daily"})
        self.base = collection + "/" + p.json()["profile_id"]
        stream = BytesIO()
        Image.new("L", (80, 40), 255).save(stream, "PNG")
        img = await self.client.post(self.base + "/originals?source=scan",
            headers={"X-Filename": "page.png"}, content=stream.getvalue())
        self.page = self.base + "/originals/" + img.json()["id"]
        self.url = self.page + "/annotations"
        self.data = dict(text="雨", status="confirmed", revision=0, segment_revision=0)
        self.recipe = dict(revision=0, settings={}, regions=[
            dict(id="a", box=[1, 2, 20, 21], kind="character")])

    async def test_history_and_conflicts(self):
        url = self.url + "/page"
        first = (await self.client.put(url, json=self.data)).json()
        self.assertEqual((await self.client.put(url, json=self.data)).status_code, 409)
        corrected = self.data | first | {"text": "雪\n  結晶。"}
        self.assertEqual((await self.client.put(url, json=corrected)).status_code, 200)
        async with running_client(self.folder) as client:
            log = (await client.get(url)).json()
            self.assertEqual([i["text"] for i in log], ["雪\n  結晶。", "雨"])
            self.assertEqual((await client.get(self.url)).json()["items"][0]["status"], "confirmed")

    async def test_unicode_and_exclusion(self):
        await self.client.put(self.page + "/segments", json=self.recipe)
        url = self.url + "/r-a"
        data = self.data | {"segment_revision": 1}
        for text in ("  ", "人人"):
            self.assertEqual((await self.client.put(url, json=data | {"text":text})).status_code,422)
        for text in ("か\u3099", "شَ", "한", "字", "e\u0301"):
            result = await self.client.put(url, json=data | {"text":text})
            self.assertEqual(result.status_code,200)
            data.update(result.json())
        data.update(status="excluded", text="")
        self.assertEqual((await self.client.put(url,json=data)).status_code,422)
        self.assertEqual((await self.client.put(url,json=data | {"note":"旁注"})).status_code,200)

    async def test_changed_geometry_and_clear(self):
        path = self.page + "/segments"
        recipe = (await self.client.put(path,json=self.recipe)).json()["recipe"]
        url = self.url + "/r-a"
        edit = self.data | {"segment_revision":1}
        version = (await self.client.put(url,json=edit)).json()["revision"]
        recipe["regions"][0]["box"][0] = 2
        self.assertEqual((await self.client.put(path,json=recipe)).status_code,200)
        self.assertEqual((await self.client.put(url,json=edit | {"revision":version})).status_code,409)
        item = (await self.client.get(self.url)).json()["items"][1]
        self.assertEqual((item["stale"], item["status"], item["text"]), (True,"draft","雨"))
        self.assertEqual((await self.client.delete(path+"?revision=2")).status_code,409)
        deleted = await self.client.delete(url+f"?revision={version}&segment_revision=2")
        self.assertEqual(deleted.status_code,204)
        self.assertEqual((await self.client.delete(path+"?revision=2")).status_code,204)

    async def test_isolation(self):
        for wrong in (self.url.replace(self.base.split("/")[3], "wrong"),
                      self.url.replace(self.base.split("/")[-1], "wrong")):
            self.assertEqual((await self.client.get(wrong)).status_code,404)
            self.assertEqual((await self.client.put(wrong+"/page",json=self.data)).status_code,404)
        self.assertEqual((await self.client.put(self.url+"/r-x",json=self.data)).status_code,404)

    async def test_ink_corrections(self):
        result = await self.client.post(self.base+"/ink",json=dict(
            text="X",scripts=["Latn"],consent_ref="self",devices=["touch"],
            trajectory=[[dict(x=1,y=2,t_ms=0)]]))
        url = self.base+"/ink/"+result.json()["id"]
        target = url+"/annotations/page"
        for status in ("draft","confirmed","excluded"):
            self.data.update(status=status,note="test")
            self.data.update((await self.client.put(target,json=self.data)).json())
            export = await self.client.get(url+"?download=true")
            if status == "excluded":
                self.assertEqual(export.status_code,409)
                continue
            self.assertEqual(list(errors(export.text.splitlines())),[])
            sample = json.loads(export.text)
            self.assertEqual(sample["reviewed"],status=="confirmed")
            self.assertEqual(sample["text"],"雨" if status=="confirmed" else "X")
            self.assertEqual(sample["scripts"],["Hani"] if status=="confirmed" else ["Latn"])
        await self.client.delete(url)
        with closing(sqlite3.connect(Path(self.folder)/"studio.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM annotations").fetchone()[0],0)

    async def test_migrate_5(self):
        with closing(sqlite3.connect(Path(self.folder)/"studio.sqlite3")) as db, db:
            db.execute("DROP TABLE dataset_meta")
            db.execute("DROP TABLE annotations")
            db.execute("UPDATE studio_meta SET value='5' WHERE key='db_version'")
        async with running_client(self.folder) as client:
            self.assertEqual((await client.get(self.url)).json()["items"][0]["status"],"pending")
