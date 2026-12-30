"""Local, unreviewed canvas pages with per-stroke input types."""
import json
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from tools.validate import SCHEMA
from .annotations import scripts

WIDTH, HEIGHT = 1200, 600


def migrate_ink(conn):
    conn.execute("""CREATE TABLE ink (
        id TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE RESTRICT,
        text TEXT NOT NULL, strokes INTEGER NOT NULL, points INTEGER NOT NULL,
        devices TEXT NOT NULL, sample TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.execute("CREATE INDEX ink_profile ON ink(profile_id)")
    conn.execute("UPDATE studio_meta SET value='4' WHERE key='db_version'")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Point(Strict):
    x: float = Field(ge=0, lt=WIDTH)
    y: float = Field(ge=0, lt=HEIGHT)
    t_ms: float = Field(ge=0, le=86400000)
    pressure: float | None = Field(None, ge=0, le=1)
    tilt_x: float | None = Field(None, ge=-90, le=90)
    tilt_y: float | None = Field(None, ge=-90, le=90)


class Capture(Strict):
    text: str = Field(min_length=1, max_length=500, pattern=r"\S")
    consent_ref: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,95}$")
    scripts: list[Literal["Hani", "Latn", "Hira", "Kana", "Hang", "Arab", "Zyyy", "Zinh"]] = Field(min_length=1, max_length=8)
    devices: list[Literal["pen", "touch", "mouse"]]
    trajectory: list[list[Point]] = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def validate_strokes(self):
        if len(self.devices) != len(self.trajectory) or len(set(self.scripts)) != len(self.scripts):
            raise ValueError("Invalid device or script list")
        if sum(map(len, self.trajectory)) > 50000:
            raise ValueError("Too many points")
        last = -1
        for device, stroke in zip(self.devices, self.trajectory):
            if not stroke:
                raise ValueError("Empty stroke")
            for p in stroke:
                if p.t_ms < last:
                    raise ValueError("Time moved backwards")
                if device != "pen" and any(v is not None for v in (p.pressure, p.tilt_x, p.tilt_y)):
                    raise ValueError("Pen readings on non-pen stroke")
                last = p.t_ms
        return self


def ink_routes(session):
    router = APIRouter(prefix="/{wid}/profiles/{pid}/ink")

    def profile(conn, wid, pid):
        row = conn.execute("SELECT language,style FROM profiles WHERE writer_id=? AND profile_id=?",
                           (wid, pid)).fetchone()
        if not row:
            raise HTTPException(404, "档案不存在。")
        return row

    @router.post("", status_code=201)
    def save(wid: str, pid: str, data: Capture):
        sid = uuid4().hex
        with session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = profile(conn, wid, pid)
            sample = dict(data.model_dump(exclude_none=True, exclude={"devices"}),
                          version=SCHEMA["properties"]["version"]["const"], writer_id=wid,
                          sample_id=sid, page_id=sid, language=row["language"], style=row["style"],
                          source="canvas", granularity="page", region_px=[0, 0, WIDTH, HEIGHT],
                          reviewed=False, split="pending")
            conn.execute("""INSERT INTO ink(id,profile_id,text,strokes,points,devices,sample)
                VALUES(?,?,?,?,?,?,?)""", (sid, pid, data.text, len(data.trajectory),
                    sum(map(len, data.trajectory)), json.dumps(data.devices),
                    json.dumps(sample, ensure_ascii=False, separators=(",", ":"))))
        return {"id": sid}

    @router.get("")
    def listing(wid: str, pid: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with session() as conn:
            profile(conn, wid, pid)
            return [dict(row) for row in conn.execute("""SELECT i.id, CASE WHEN a.status='confirmed'
                THEN a.text ELSE i.text END AS text, i.strokes,i.points,i.created_at
                FROM ink i LEFT JOIN annotations a ON a.revision=(
                    SELECT MAX(revision) FROM annotations WHERE ink_id=i.id)
                WHERE i.profile_id=? ORDER BY i.rowid DESC""", (pid,))]

    @router.get("/{sid}")
    def detail(wid: str, pid: str, sid: str, download: bool = False):
        with session() as conn:
            profile(conn, wid, pid)
            annotation = conn.execute("SELECT status,text FROM annotations WHERE ink_id=? ORDER BY revision DESC LIMIT 1",
                                      (sid,)).fetchone()
            row = conn.execute("SELECT sample,devices FROM ink WHERE profile_id=? AND id=?",
                               (pid, sid)).fetchone()
        if not row:
            raise HTTPException(404, "轨迹不存在。")
        headers = {"Cache-Control": "no-store"}
        if download and annotation and annotation["status"] == "excluded":
            raise HTTPException(409, "已排除的轨迹不能导出。")
        if download or (annotation and annotation["status"] == "confirmed"):
            sample = json.loads(row["sample"])
            if download and "image" in sample:
                raise HTTPException(409, "此记录包含附件，请使用档案的导出数据集功能。")
            if not annotation or annotation["status"] != "confirmed":
                sample.update(reviewed=False, split="pending")
            else:
                sample.update(text=annotation["text"], scripts=scripts(annotation["text"]), reviewed=True)
            row = {"sample":json.dumps(sample,ensure_ascii=False), "devices":row["devices"]}
        if download:
            headers["Content-Disposition"] = f'attachment; filename="ink-{sid}.jsonl"'
            return Response(row["sample"] + "\n", media_type="application/x-ndjson", headers=headers)
        return Response('{"sample":' + row["sample"] + ',"devices":' + row["devices"] + '}',
                        media_type="application/json", headers=headers)

    @router.delete("/{sid}", status_code=204)
    def delete(wid: str, pid: str, sid: str):
        with session() as conn:
            profile(conn, wid, pid)
            if not conn.execute("DELETE FROM ink WHERE profile_id=? AND id=?", (pid, sid)).rowcount:
                raise HTTPException(404, "轨迹不存在。")

    return router
