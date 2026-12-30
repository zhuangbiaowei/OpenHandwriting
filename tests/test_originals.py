import hashlib
import sqlite3
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import quote

from PIL import Image
from test_backend import running_client


def sample(fmt="PNG", color="navy"):
    buf = BytesIO()
    Image.new("RGB", (600, 240), color).save(buf, format=fmt)
    return buf.getvalue()


class OriginalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        self.client = await self.enterAsyncContext(running_client(self.folder))
        self.profile = await self.create("en")
        self.base = self.profile + "/originals"
        self.raw = sample()

    async def create(self, lang):
        writer = await self.client.post("/api/writers", json={"name": "Alex"})
        profiles = "/api/writers/" + writer.json()["writer_id"] + "/profiles"
        profile = await self.client.post(profiles, json={"language": lang, "style": "daily"})
        return profiles + "/" + profile.json()["profile_id"]

    async def upload(self, body, name="原稿.png", base=None):
        return await self.client.post((base or self.base) + "?source=scan", content=body,
                                      headers={"X-Filename": quote(name)})

    async def test_roundtrip_restart_and_thumbnail(self):
        item = (await self.upload(self.raw)).json()
        self.assertEqual(item["sha256"], hashlib.sha256(self.raw).hexdigest())
        self.assertEqual(item["filename"], "原稿.png")
        url = self.base + "/" + item["id"]
        async with running_client(self.folder) as client:
            self.assertEqual((await client.get(self.base)).json(), [item])
            self.assertEqual((await client.get(url)).content, self.raw)
            self.assertEqual((await client.get(url + "?view=preview")).content, self.raw)
            thumb = await client.get(url + "?view=thumb")
            self.assertEqual(Image.open(BytesIO(thumb.content)).size, (480, 192))

    async def test_duplicate_and_isolation(self):
        item = (await self.upload(self.raw)).json()
        self.assertEqual((await self.upload(self.raw, "copy.png")).status_code, 409)
        self.assertEqual((await self.upload(sample("JPEG"), "a.jpg")).status_code, 201)
        other = await self.create("ja") + "/originals"
        self.assertEqual((await self.upload(self.raw, base=other)).status_code, 201)
        wrong = other.split("/profiles/")[0] + "/profiles/" + self.base.split("/profiles/")[1]
        for base in (other, wrong):
            for method in ("GET", "DELETE"):
                res = await self.client.request(method, base + "/" + item["id"])
                self.assertEqual(res.status_code, 404)
        self.assertEqual(len((await self.client.get(self.base)).json()), 2)

    async def test_delete_guards(self):
        item = (await self.upload(self.raw)).json()
        self.assertEqual((await self.client.delete(self.profile)).status_code, 409)
        conflict = await self.client.put(self.profile, json={"language":"ar", "style":"daily"})
        self.assertEqual(conflict.status_code, 409)
        url = self.base + "/" + item["id"]
        self.assertEqual((await self.client.delete(url)).status_code, 204)
        self.assertEqual((await self.client.get(url)).status_code, 404)
        self.assertEqual((await self.client.delete(self.profile)).status_code, 204)

    async def test_invalid(self):
        for body, name, code in [(b"not an image", "a.jpg", 415), (self.raw, "../a.png", 422),
                                 (self.raw, "b.jpg", 415), (self.raw[:40], "a.png", 415)]:
            self.assertEqual((await self.upload(body, name)).status_code, code)
        for limit in ("MAX_BYTES", "MAX_PIXELS"):
            with patch("backend.originals." + limit, 10):
                self.assertEqual((await self.upload(self.raw)).status_code, 413)
        self.assertEqual((await self.client.get(self.base)).json(), [])

    async def test_v2_migration(self):
        with closing(sqlite3.connect(Path(self.folder) / "studio.sqlite3")) as db, db:
            db.execute("DROP TABLE dataset_meta")
            db.execute("DROP TABLE annotations")
            db.execute("DROP TABLE segments")
            db.execute("DROP TABLE ink")
            db.execute("DROP TABLE originals")
            db.execute("UPDATE studio_meta SET value='2' WHERE key='db_version'")
        async with running_client(self.folder) as client:
            self.assertEqual((await client.get(self.profile)).json()["style"], "daily")
            self.assertEqual((await client.get(self.base)).json(), [])
