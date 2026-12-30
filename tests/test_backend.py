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
