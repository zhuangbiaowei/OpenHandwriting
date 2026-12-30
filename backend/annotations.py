"""Append-only transcription revisions for manuscript regions and digital ink."""
import json
from typing import Literal

import regex
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

Source = Literal["originals", "ink"]
SCRIPTS = {"Hani": "Han", "Latn": "Latin", "Hira": "Hiragana", "Kana": "Katakana",
           "Hang": "Hangul", "Arab": "Arabic", "Zyyy": "Common", "Zinh": "Inherited"}


def scripts(text):
    return [key for key, name in SCRIPTS.items() if regex.search(r"\p{sc=" + name + "}", text)]


def migrate_annotations(conn):
    conn.execute("""CREATE TABLE annotations (
        revision INTEGER PRIMARY KEY AUTOINCREMENT,
        original_id TEXT REFERENCES originals(id) ON DELETE CASCADE,
        ink_id TEXT REFERENCES ink(id) ON DELETE CASCADE,
        target TEXT NOT NULL, text TEXT NOT NULL, note TEXT NOT NULL,
        status TEXT NOT NULL, geometry TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CHECK ((original_id IS NULL) != (ink_id IS NULL)))""")
    for key in ("original_id", "ink_id"):
        conn.execute(f"CREATE INDEX annotations_{key} ON annotations({key},target,revision)")
    conn.execute("UPDATE studio_meta SET value='6' WHERE key='db_version'")


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=0)
    segment_revision: int = Field(ge=0)
    text: str = Field(max_length=20000)
    note: str = Field(default="", max_length=500)
    status: Literal["draft", "confirmed", "excluded"]


def check_removed(conn, oid, remaining):
    for row in conn.execute("SELECT DISTINCT target FROM annotations WHERE original_id=?", (oid,)):
        if row[0] != "page" and row[0] not in remaining:
            raise HTTPException(409, "选区已有标注，请先在文字校对中清除对应记录。")


def image_targets(raw):
    recipe = json.loads(raw or "{}")
    settings = recipe.get("settings", {"angle":0, "mode":"color", "threshold":155,
                                       "contrast":False, "denoise":False})
    settings["angle"] = float(settings["angle"]) % 360
    if settings["mode"] != "binary":
        settings.pop("threshold", None)
    def signature(box, kind, parent=None):
        return json.dumps([settings, box, kind, parent], sort_keys=True)
    items = {"page": ("page", signature(recipe.get("crop"), "page"), "")}
    for region in recipe.get("regions", []):
        kind = region["kind"]
        items["r-" + region["id"]] = (kind, signature(region["box"], kind, region["parent"]), "")
    return recipe.get("revision", 0), items


def targets(conn, wid, pid, source, sid):
    if not conn.execute("SELECT 1 FROM profiles WHERE writer_id=? AND profile_id=?", (wid,pid)).fetchone():
        raise HTTPException(404, "档案不存在。")
    if source == "ink":
        row = conn.execute("SELECT text FROM ink WHERE id=? AND profile_id=?", (sid,pid)).fetchone()
        if row:
            return 0, {"page": ("page", "", row[0])}
    else:
        row = conn.execute("""SELECT s.recipe FROM originals o LEFT JOIN segments s ON o.id=s.original_id
            WHERE o.id=? AND o.profile_id=?""", (sid,pid)).fetchone()
        if row:
            return image_targets(row[0])
    raise HTTPException(404, "手稿或轨迹不存在。")


def effective_items(items, latest):
    result = []
    for target, (kind, geometry, initial) in items.items():
        row = latest.get(target)
        stale = row is not None and row["geometry"] != geometry
        result.append(dict(target=target, kind=kind, stale=stale,
            status=("draft" if stale else row["status"]) if row else "pending",
            text=row["text"] if row else initial, note=row["note"] if row else "",
            revision=row["revision"] if row else 0))
    return result


def annotation_routes(session):
    router = APIRouter(prefix="/{wid}/profiles/{pid}/{source}/{sid}/annotations")

    @router.get("")
    def listing(wid: str, pid: str, source: Source, sid: str, response: Response):
        key = "original_id" if source == "originals" else "ink_id"
        with session() as conn:
            conn.execute("BEGIN")
            version, items = targets(conn,wid,pid,source,sid)
            latest = {r["target"]: r for r in conn.execute(f"""SELECT * FROM annotations
                WHERE revision IN (SELECT MAX(revision) FROM annotations WHERE {key}=? GROUP BY target)""",(sid,))}
        result = effective_items(items, latest)
        response.headers["Cache-Control"] = "no-store"
        return {"segment_revision": version, "items": result, "original_text": items["page"][2]}

    @router.get("/{target}")
    def history(wid: str, pid: str, source: Source, sid: str, target: str, response: Response):
        key = "original_id" if source == "originals" else "ink_id"
        response.headers["Cache-Control"] = "no-store"
        with session() as conn:
            _, items = targets(conn,wid,pid,source,sid)
            if target not in items:
                raise HTTPException(404, "选区不存在。")
            return [dict(r) for r in conn.execute(f"""SELECT revision,text,note,status,created_at
                FROM annotations WHERE {key}=? AND target=? ORDER BY revision DESC""",(sid,target))]

    def verify(conn, wid, pid, source, sid, target, revision, segment_revision):
        version, items = targets(conn,wid,pid,source,sid)
        if target not in items:
            raise HTTPException(404, "选区不存在。")
        key = "original_id" if source == "originals" else "ink_id"
        latest = conn.execute(f"SELECT MAX(revision) FROM annotations WHERE {key}=? AND target=?",
                              (sid,target)).fetchone()[0] or 0
        if revision != latest or version != segment_revision:
            raise HTTPException(409, "标注或切分已修改，请重新打开后核对。")
        return items[target]

    @router.put("/{target}")
    def update(wid: str, pid: str, source: Source, sid: str, target: str, edit: Edit):
        with session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            kind, geometry, _ = verify(conn,wid,pid,source,sid,target,edit.revision,edit.segment_revision)
            if edit.status == "confirmed":
                if not edit.text.strip() or not scripts(edit.text):
                    raise HTTPException(422, "请先填写有效转写文字。")
                if kind == "character" and not regex.fullmatch(r"\X",edit.text):
                    raise HTTPException(422, "单字选区只可确认一个字素，组合附标可保留。")
            if edit.status == "excluded" and not edit.note.strip():
                raise HTTPException(422, "请说明排除原因。")
            revision = conn.execute("""INSERT INTO annotations
                (original_id,ink_id,target,text,note,status,geometry) VALUES(?,?,?,?,?,?,?)""",
                (sid if source=="originals" else None, sid if source=="ink" else None,
                 target,edit.text,edit.note,edit.status,geometry)).lastrowid
            return {"revision": revision}

    @router.delete("/{target}",status_code=204)
    def clear(wid: str, pid: str, source: Source, sid: str, target: str, revision: int, segment_revision: int):
        key = "original_id" if source=="originals" else "ink_id"
        with session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            verify(conn,wid,pid,source,sid,target,revision,segment_revision)
            conn.execute(f"DELETE FROM annotations WHERE {key}=? AND target=?", (sid,target))

    return router
