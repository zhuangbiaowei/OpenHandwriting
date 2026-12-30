"""Profile-scoped sample inventory. Never read image blobs or stroke arrays here."""
import json
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Response

from .annotations import effective_items, image_targets


def inventory(conn, pid, source):
    images = source == "originals"
    key = "original_id" if images else "ink_id"
    latest = defaultdict(dict)
    for row in conn.execute(f"""SELECT a.* FROM annotations a JOIN (
        SELECT MAX(n.revision) AS rev FROM annotations n
        JOIN {source} s ON s.id=n.{key} WHERE s.profile_id=?
        GROUP BY n.{key}, n.target
    ) ON a.revision=rev""", (pid,)):
        latest[row[key]][row["target"]] = row
    query = ("""SELECT o.id,o.filename,o.source,o.created_at,s.recipe FROM originals o
        LEFT JOIN segments s ON o.id=s.original_id WHERE o.profile_id=? ORDER BY o.rowid DESC"""
        if images else """SELECT id,text,created_at FROM ink WHERE profile_id=? ORDER BY rowid DESC""")
    splits = {row["sid"]:row["split"] for row in conn.execute(
        f"SELECT d.{key} AS sid,d.split FROM dataset_meta d JOIN {source} s ON s.id=d.{key} WHERE s.profile_id=?",
        (pid,))}
    for row in conn.execute(query, (pid,)):
        sid = row["id"]
        parents = {}
        if images:
            _, targets = image_targets(row["recipe"])
            for region in json.loads(row["recipe"] or "{}").get("regions", []):
                parents["r-"+region["id"]] = "r-"+region["parent"] if region["parent"] else "page"
        else:
            targets = {"page": ("page", "", row["text"])}
        for index, item in enumerate(effective_items(targets, latest[sid])):
            item.pop("note")
            yield dict(item, sid=sid, split=splits.get(sid,"pending"), source=row["source"] if images else "canvas",
                       name=row["filename"] if images else "在线书写", created_at=row["created_at"],
                       position=index, parent=parents.get(item["target"]))


def sample_routes(session):
    router = APIRouter()

    @router.get("/{wid}/profiles/{pid}/samples")
    def samples(wid: str, pid: str, response: Response):
        response.headers["Cache-Control"] = "private, no-store"
        with session() as conn:
            conn.execute("BEGIN")
            if not conn.execute("SELECT 1 FROM profiles WHERE writer_id=? AND profile_id=?",
                                (wid, pid)).fetchone():
                raise HTTPException(404, "档案不存在。")
            return sorted([*inventory(conn, pid, "originals"), *inventory(conn, pid, "ink")],
                          key=lambda item: item["created_at"], reverse=True)

    return router
