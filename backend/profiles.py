"""Local writer and handwriting profile registry."""
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from .originals import image_routes
from .ink import ink_routes
from .annotations import annotation_routes
from .recompose import routes as recompose_routes
from .samples import sample_routes
from .datasets import dataset_routes


class Details(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    notes: str = Field(default="", max_length=500)


class Writer(Details):
    name: str = Field(min_length=1, max_length=80)


class Profile(Details):
    language: Literal["zh-CN", "zh", "en", "ja", "ko", "ar"]
    style: str = Field(min_length=1, max_length=80)


def migrate(conn):
    version = conn.execute("SELECT value FROM studio_meta WHERE key='db_version'").fetchone()
    if version in (("2",), ("3",)):
        return
    if version != ("1",):
        raise RuntimeError("Unsupported Studio database version")
    conn.execute("""CREATE TABLE writers (
        writer_id TEXT PRIMARY KEY, name TEXT NOT NULL, notes TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    conn.execute("""CREATE TABLE profiles (
        profile_id TEXT PRIMARY KEY,
        writer_id TEXT NOT NULL REFERENCES writers(writer_id) ON DELETE RESTRICT,
        language TEXT NOT NULL, style TEXT NOT NULL, notes TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(writer_id, language, style))""")
    conn.execute("UPDATE studio_meta SET value='2' WHERE key='db_version'")


def routes(db: Path):
    router = APIRouter(prefix="/api/writers")

    @contextmanager
    def session():
        try:
            with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True)) as conn, conn:
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA foreign_keys=ON")
                yield conn
        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
                raise HTTPException(409, "该语言已有同名风格，请换一个名称。") from exc
            raise HTTPException(409, "仍有关联记录，请先处理下属档案、原件、切分记录或轨迹。") from exc
        except sqlite3.OperationalError as exc:
            raise HTTPException(503, "本地数据库暂不可用。") from exc

    def one(cursor):
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(404, "书写者或档案不存在，请刷新。")
        return dict(row)

    def writer(conn, writer_id):
        return one(conn.execute("SELECT * FROM writers WHERE writer_id=?", (writer_id,)))

    @router.get("")
    def writers():
        with session() as conn:
            return [dict(row) for row in conn.execute("""
                SELECT w.*, COUNT(p.profile_id) AS profile_count FROM writers w
                LEFT JOIN profiles p ON p.writer_id=w.writer_id
                GROUP BY w.writer_id ORDER BY w.rowid""")]

    @router.post("", status_code=201)
    def create_writer(data: Writer):
        with session() as conn:
            return one(conn.execute("INSERT INTO writers(writer_id,name,notes) VALUES(?,?,?) RETURNING *",
                                    (uuid4().hex, data.name, data.notes)))

    @router.get("/{wid}")
    def get_writer(wid: str):
        with session() as conn:
            return writer(conn, wid)

    @router.put("/{wid}")
    def edit_writer(wid: str, data: Writer):
        with session() as conn:
            return one(conn.execute("UPDATE writers SET name=?,notes=? WHERE writer_id=? RETURNING *",
                                    (data.name, data.notes, wid)))

    @router.delete("/{wid}", status_code=204)
    def delete_writer(wid: str):
        with session() as conn:
            one(conn.execute("DELETE FROM writers WHERE writer_id=? RETURNING writer_id", (wid,)))

    @router.get("/{wid}/profiles")
    def profiles(wid: str):
        with session() as conn:
            writer(conn, wid)
            return [dict(row) for row in conn.execute(
                """SELECT p.*,
                    (SELECT COUNT(*) FROM originals o WHERE o.profile_id=p.profile_id) AS original_count,
                    (SELECT COUNT(*) FROM ink i WHERE i.profile_id=p.profile_id) AS ink_count
                    FROM profiles p WHERE writer_id=? ORDER BY p.rowid""", (wid,))]

    @router.post("/{wid}/profiles", status_code=201)
    def create_profile(wid: str, data: Profile):
        with session() as conn:
            writer(conn, wid)
            return one(conn.execute("""INSERT INTO profiles(profile_id,writer_id,language,style,notes)
                VALUES(?,?,?,?,?) RETURNING *""", (uuid4().hex, wid, data.language, data.style, data.notes)))

    @router.get("/{wid}/profiles/{pid}")
    def get_profile(wid: str, pid: str):
        with session() as conn:
            return one(conn.execute("SELECT * FROM profiles WHERE writer_id=? AND profile_id=?", (wid, pid)))

    @router.put("/{wid}/profiles/{pid}")
    def edit_profile(wid: str, pid: str, data: Profile):
        with session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("""SELECT 1 FROM profiles p WHERE p.writer_id=? AND p.profile_id=?
                AND p.language<>? AND (EXISTS (SELECT 1 FROM originals WHERE profile_id=p.profile_id)
                OR EXISTS (SELECT 1 FROM ink WHERE profile_id=p.profile_id))""", (wid, pid, data.language)).fetchone():
                raise HTTPException(409, "已有原件或轨迹，不能更改档案语言。")
            return one(conn.execute("""UPDATE profiles SET language=?,style=?,notes=?
                WHERE writer_id=? AND profile_id=? RETURNING *""",
                                    (data.language, data.style, data.notes, wid, pid)))

    @router.delete("/{wid}/profiles/{pid}", status_code=204)
    def delete_profile(wid: str, pid: str):
        with session() as conn:
            one(conn.execute("DELETE FROM profiles WHERE writer_id=? AND profile_id=? RETURNING profile_id",
                             (wid, pid)))

    router.include_router(image_routes(session))
    router.include_router(ink_routes(session))
    router.include_router(annotation_routes(session))
    router.include_router(sample_routes(session))
    router.include_router(recompose_routes(session))
    router.include_router(dataset_routes(session))
    return router
