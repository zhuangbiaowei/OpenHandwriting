"""Local Studio API. Start with python -m uvicorn backend.main:app."""
import json
import os
import sqlite3
import tempfile
from contextlib import asynccontextmanager, closing
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from .profiles import migrate, routes
from .originals import migrate_images
from .ink import migrate_ink
from .segments import migrate_segments
from .annotations import migrate_annotations
from .datasets import migrate_datasets

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend/dist"


def create_app(data_dir: Path | None = None) -> FastAPI:
    folder = data_dir or Path(os.getenv("OH_DATA_DIR") or ROOT / ".local")
    db = folder.expanduser().resolve() / "studio.sqlite3"
    schema = json.loads((ROOT / "schemas/sample.schema.json").read_text(encoding="utf8"))
    version = schema["properties"]["version"]["const"]

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_meta'").fetchone()
            if existing:
                old = conn.execute("SELECT value FROM studio_meta WHERE key='db_version'").fetchone()
                if not old or old[0] not in tuple("1234567"):
                    raise RuntimeError("Unsupported Studio database version")
                if old[0] != "7":
                    # The reserved lock keeps other writers out while a second connection reads.
                    with tempfile.NamedTemporaryFile(dir=db.parent, prefix=f"before-v{old[0]}-",
                                                     suffix=".sqlite3", delete=False) as f:
                        backup = Path(f.name)
                    try:
                        with closing(sqlite3.connect(db)) as source, closing(sqlite3.connect(backup)) as target:
                            source.backup(target)
                    except Exception:
                        backup.unlink(missing_ok=True)
                        raise
            conn.execute("CREATE TABLE IF NOT EXISTS studio_meta "
                         "(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.execute("INSERT OR IGNORE INTO studio_meta VALUES ('db_version', '1')")
            version_row = conn.execute("SELECT value FROM studio_meta WHERE key='db_version'").fetchone()
            if version_row not in (("4",), ("5",), ("6",), ("7",)):
                migrate(conn)
                migrate_images(conn)
                migrate_ink(conn)
            if version_row not in (("5",), ("6",), ("7",)):
                migrate_segments(conn)
            if version_row not in (("6",), ("7",)):
                migrate_annotations(conn)
            if version_row != ("7",):
                migrate_datasets(conn)
        yield

    api = FastAPI(title="OpenHandwriting Studio", version="0.1.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None)

    @api.middleware("http")
    async def local_browser(request, call_next):
        if request.headers.get("sec-fetch-site") == "cross-site" and request.method not in ("GET", "HEAD"):
            return JSONResponse({"detail": "Cross-site write blocked"}, status_code=403)
        return await call_next(request)

    @api.get("/api/health")
    def health():
        try:
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
                row = conn.execute("SELECT value FROM studio_meta WHERE key='db_version'").fetchone()
        except sqlite3.Error:
            row = None
        if row != ("7",):
            raise HTTPException(status_code=503, detail="SQLite unavailable or incompatible")
        return {"status": "ok", "database": "sqlite", "schema_version": version}

    api.include_router(routes(db))

    if (DIST / "index.html").is_file():
        api.mount("/", StaticFiles(directory=DIST, html=True), name="studio")
    return api


app = create_app()
