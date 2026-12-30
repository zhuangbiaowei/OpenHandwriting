import sqlite3
from contextlib import closing
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from httpx import ASGITransport, AsyncClient

from backend.main import create_app
from tools.validate import SCHEMA


@asynccontextmanager
async def running_client(folder):
    app = create_app(Path(folder))
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
            yield client


class BackendTests(unittest.IsolatedAsyncioTestCase):
    async def test_cross_site_write(self):
        with TemporaryDirectory() as folder:
            async with running_client(folder) as client:
                r = await client.post("/api/writers", json={"name": "example"},
                                      headers={"Sec-Fetch-Site": "cross-site"})
                self.assertEqual(r.status_code, 403)

    async def test_restart_and_schema(self):
        with TemporaryDirectory() as folder:
            for _ in range(2):
                async with running_client(folder) as client:
                    response = await client.get("/api/health")
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), {
                        "status": "ok", "database": "sqlite",
                        "schema_version": SCHEMA["properties"]["version"]["const"]
                    })

    async def test_missing_database(self):
        with TemporaryDirectory() as folder:
            async with running_client(folder) as client:
                db = Path(folder) / "studio.sqlite3"
                db.unlink()
                response = await client.get("/api/health")
                self.assertEqual(response.status_code, 503)
                self.assertFalse(db.exists())


class RegistryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name

    async def writer(self, client):
        result = await client.post("/api/writers", json={"name": "  林  "})
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["name"], "林")
        return "/api/writers/" + result.json()["writer_id"]

    async def test_migration_and_restart(self):
        with closing(sqlite3.connect(Path(self.folder) / "studio.sqlite3")) as db, db:
            db.execute("CREATE TABLE studio_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.execute("INSERT INTO studio_meta VALUES ('db_version','1'),('old','kept')")
        async with running_client(self.folder) as client:
            url = await self.writer(client)
            await client.put(url, json={"name": "林林", "notes": "测试"})
            await client.post(url + "/profiles", json={"language": "ko", "style": "메모"})
        async with running_client(self.folder) as client:
            self.assertEqual((await client.get(url)).json()["name"], "林林")
            self.assertEqual((await client.get(url + "/profiles")).json()[0]["style"], "메모")
        with closing(sqlite3.connect(Path(self.folder) / "studio.sqlite3")) as db:
            snapshot, = Path(self.folder).glob("before-v1-*.sqlite3")
            with closing(sqlite3.connect(snapshot)) as original:
                self.assertEqual(dict(original.execute("SELECT * FROM studio_meta")), {"db_version":"1", "old":"kept"})
            self.assertEqual(dict(db.execute("SELECT * FROM studio_meta")), {"db_version": "7", "old": "kept"})

    async def test_languages_styles_and_duplicates(self):
        async with running_client(self.folder) as client:
            url = await self.writer(client) + "/profiles"
            for lang in ["zh-CN", "en", "ja", "ko", "ar", "zh"]:
                data = {"language": lang, "style": "笔记"}
                self.assertEqual((await client.post(url, json=data)).status_code, 201)
                self.assertEqual((await client.post(url, json=data)).status_code, 409)
            self.assertEqual((await client.post(url, json={"language":"ja","style":"硬筆"})).status_code, 201)
            self.assertEqual(len((await client.get(url)).json()), 7)

    async def test_ownership_and_deletion(self):
        async with running_client(self.folder) as client:
            a, b = await self.writer(client), await self.writer(client)
            data = {"language": "en", "style": "daily"}
            created = await client.post(a + "/profiles", json=data)
            path = "/profiles/" + created.json()["profile_id"]
            self.assertEqual((await client.get(b + "/profiles")).json(), [])
            for method in ("GET", "PUT", "DELETE"):
                result = await client.request(method, b + path, json=data)
                self.assertEqual(result.status_code, 404)
            self.assertEqual((await client.delete(a)).status_code, 409)
            self.assertEqual((await client.get("/api/writers")).json()[0]["profile_count"], 1)
            await client.put(a + path, json={"language":"ar","style":"يومي"})
            self.assertEqual((await client.get(a + path)).json()["style"], "يومي")
            self.assertEqual((await client.delete(a + path)).status_code, 204)
            self.assertEqual((await client.delete(a)).status_code, 204)
            self.assertEqual((await client.get(a)).status_code, 404)

    async def test_invalid_input(self):
        async with running_client(self.folder) as client:
            self.assertEqual((await client.post("/api/writers", json={"name":" "})).status_code, 422)
            url = await self.writer(client) + "/profiles"
            for data in [{"language":"fr","style":"daily"}, {"language":"en","style":" "},
                         {"language":"en","style":"a","writer_id":"fake"}]:
                self.assertEqual((await client.post(url, json=data)).status_code, 422)
