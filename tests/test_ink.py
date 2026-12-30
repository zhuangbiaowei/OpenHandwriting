import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from test_backend import running_client
from tools.validate import errors


class InkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = TemporaryDirectory()
        self.folder = tmp.name
        self.addCleanup(tmp.cleanup)
        self.client = await self.enterAsyncContext(running_client(self.folder))
        writer = await self.client.post("/api/writers", json={"name": "Lin"})
        self.writers = "/api/writers/" + writer.json()["writer_id"] + "/profiles"
        self.profile = await self.create_profile("ja")
        self.base = self.profile + "/ink"
        self.data = {
            "text": "あい", "consent_ref": "self", "scripts": ["Hira"],
            "devices": ["touch", "pen"],
            "trajectory": [[{"x": 0, "y": 30, "t_ms": 0}],
                           [{"x": 75, "y": 0, "t_ms": 10, "pressure": 0.6,
                             "tilt_x": -15, "tilt_y": 5}]]
        }

    async def create_profile(self, lang):
        r = await self.client.post(self.writers, json={"language": lang, "style": "daily"})
        return self.writers + "/" + r.json()["profile_id"]

    async def save(self):
        r = await self.client.post(self.base, json=self.data)
        self.assertEqual(r.status_code, 201)
        return "/" + r.json()["id"]

    async def test_export_after_restart(self):
        path = self.base + await self.save()
        async with running_client(self.folder) as client:
            detail = (await client.get(path)).json()
            self.assertEqual(detail["devices"], self.data["devices"])
            export = await client.get(path + "?download=true")
            self.assertEqual(list(errors(export.text.splitlines())), [])
            row = json.loads(export.text)
            self.assertEqual(row, detail["sample"])
            self.assertEqual(row["trajectory"], self.data["trajectory"])
            self.assertEqual(row["split"], "pending")
            self.assertFalse(row["reviewed"])
            self.assertEqual(row["language"], "ja")

    async def test_bad_inputs(self):
        for change in ({"devices": ["touch"]}, {"scripts": ["Hira", "Hira"]},
                       {"consent_ref": ""}, {"text": " "}, {"split": "train"},
                       {"devices": ["touch", "mouse"]}, {"trajectory": [[], []]}):
            with self.subTest(change=change):
                r = await self.client.post(self.base, json=self.data | change)
                self.assertEqual(r.status_code, 422)
        for change in ({"x": 1200}, {"y": 600}, {"tilt_x": 91}, {"pressure": 1.1}, {"t_ms": -1}):
            with self.subTest(change=change):
                self.data["trajectory"][1][0] = {"x": 1, "y": 1, "t_ms": 10} | change
                self.assertEqual((await self.client.post(self.base, json=self.data)).status_code, 422)
        self.data["trajectory"][0][0]["t_ms"] = 25
        self.data["trajectory"][1][0]["t_ms"] = 20
        self.assertEqual((await self.client.post(self.base, json=self.data)).status_code, 422)
        self.assertEqual((await self.client.get(self.base)).json(), [])

    async def test_isolation(self):
        sid = await self.save()
        other = await self.create_profile("ar") + "/ink"
        wrong = self.base.replace(self.base.split("/")[3], "other")
        for path in (other, wrong):
            self.assertEqual((await self.client.get(path + sid)).status_code, 404)
            self.assertEqual((await self.client.delete(path + sid)).status_code, 404)
        self.assertEqual((await self.client.post(wrong, json=self.data)).status_code, 404)
        self.assertEqual((await self.client.get(other)).json(), [])

    async def test_protection_and_snapshot(self):
        sid = await self.save()
        self.assertEqual((await self.client.get(self.writers)).json()[0]["ink_count"], 1)
        self.assertEqual((await self.client.delete(self.profile)).status_code, 409)
        for language, status in [("en", 409), ("ja", 200)]:
            r = await self.client.put(self.profile, json={"language": language, "style": "new"})
            self.assertEqual(r.status_code, status)
        self.assertEqual((await self.client.get(self.base + sid)).json()["sample"]["style"], "daily")
        self.assertEqual((await self.client.delete(self.base + sid)).status_code, 204)
        self.assertEqual((await self.client.delete(self.profile)).status_code, 204)

    async def test_upgrade_v3(self):
        with closing(sqlite3.connect(Path(self.folder) / "studio.sqlite3")) as db, db:
            db.execute("DROP TABLE dataset_meta")
            db.execute("DROP TABLE annotations")
            db.execute("DROP TABLE segments")
            db.execute("DROP TABLE ink")
            db.execute("UPDATE studio_meta SET value='3' WHERE key='db_version'")
        async with running_client(self.folder) as client:
            self.assertEqual((await client.get(self.base)).json(), [])
            self.assertEqual((await client.get(self.profile + "/originals")).json(), [])
