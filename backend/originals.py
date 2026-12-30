"""Original images and disposable thumbnails, committed atomically."""
import hashlib
from io import BytesIO
from typing import Literal
from urllib.parse import quote, unquote
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Request, Response
from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool
from .segments import segment_routes

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 32_000_000
FIELDS = "id, profile_id, filename, source, mime, width, height, size, sha256, created_at"
HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


def migrate_images(conn):
    version = conn.execute("SELECT value FROM studio_meta WHERE key='db_version'").fetchone()
    if version == ("3",):
        return
    if version != ("2",):
        raise RuntimeError("Unsupported database version")
    conn.execute("""CREATE TABLE originals (
        id TEXT PRIMARY KEY,
        profile_id TEXT NOT NULL REFERENCES profiles(profile_id) ON DELETE RESTRICT,
        filename TEXT NOT NULL, source TEXT NOT NULL, mime TEXT NOT NULL,
        width INTEGER NOT NULL, height INTEGER NOT NULL, size INTEGER NOT NULL,
        sha256 TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        image BLOB NOT NULL, thumbnail BLOB NOT NULL, UNIQUE(profile_id, sha256))""")
    conn.execute("UPDATE studio_meta SET value='3' WHERE key='db_version'")


def inspect_image(data):
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as image:
            width, height = image.size
            mime = Image.MIME[image.format]
            if width * height > MAX_PIXELS:
                raise HTTPException(413, "图片超过 3200 万像素。")
            if getattr(image, "is_animated", False):
                raise HTTPException(415, "请选择单帧图片。")
            image.verify()
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as image:
            image.load()
            image.thumbnail((480, 480))
            thumb = ImageOps.exif_transpose(image).convert("RGBA")
            thumb.info.clear()
            output = BytesIO()
            thumb.save(output, format="PNG")
        return mime, width, height, output.getvalue()
    except Image.DecompressionBombError as exc:
        raise HTTPException(413, "图片尺寸过大。") from exc
    except (OSError, SyntaxError, ValueError, EOFError, OverflowError) as exc:
        raise HTTPException(415, "无法解码，请使用完整的 JPEG 或 PNG 图片。") from exc


def image_routes(session):
    router = APIRouter(prefix="/{wid}/profiles/{pid}/originals")

    def check(conn, wid, pid):
        if not conn.execute("SELECT 1 FROM profiles WHERE writer_id=? AND profile_id=?",
                            (wid, pid)).fetchone():
            raise HTTPException(404, "档案不存在。")

    @router.get("")
    def listing(wid: str, pid: str, response: Response):
        response.headers.update(HEADERS)
        with session() as conn:
            check(conn, wid, pid)
            return [dict(row) for row in conn.execute(
                f"SELECT {FIELDS} FROM originals WHERE profile_id=? ORDER BY rowid DESC", (pid,))]

    def store(wid, pid, name, source, data):
        mime, width, height, thumb = inspect_image(data)
        suffixes = (".jpg", ".jpeg") if mime == "image/jpeg" else (".png",)
        if not name.lower().endswith(suffixes):
            raise HTTPException(415, "文件扩展名与图片格式不一致。")
        digest = hashlib.sha256(data).hexdigest()
        with session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            check(conn, wid, pid)
            row = conn.execute(f"""INSERT INTO originals
                (id,profile_id,filename,source,mime,width,height,size,sha256,image,thumbnail)
                VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(profile_id,sha256) DO NOTHING
                RETURNING {FIELDS}""",
                (uuid4().hex, pid, name, source, mime, width, height, len(data), digest, data, thumb)
            ).fetchone()
            if not row:
                raise HTTPException(409, "此档案中已有相同内容的原件。")
            return dict(row)

    @router.post("", status_code=201)
    async def upload(wid: str, pid: str, request: Request, source: Literal["scan", "photo"],
                     x_filename: str = Header(max_length=2400)):
        name = unquote(x_filename).strip()
        if not name or name in (".", "..") or len(name) > 200 or any(
                c in "/\\" or not c.isprintable() for c in name):
            raise HTTPException(422, "文件名无效或过长。")
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "每张图片不能超过 20 MiB。")
            data.extend(chunk)
        return await run_in_threadpool(store, wid, pid, name, source, bytes(data))

    @router.get("/{oid}")
    def read(wid: str, pid: str, oid: str, view: Literal["download", "preview", "thumb"] = "download"):
        field = "thumbnail" if view == "thumb" else "image"
        with session() as conn:
            check(conn, wid, pid)
            row = conn.execute(f"SELECT filename,mime,{field} FROM originals WHERE profile_id=? AND id=?",
                               (pid, oid)).fetchone()
        if not row:
            raise HTTPException(404, "原件不存在。")
        headers = HEADERS.copy()
        if view == "download":
            headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(row["filename"])
        return Response(row[field], media_type="image/png" if view == "thumb" else row["mime"],
                        headers=headers)

    @router.delete("/{oid}", status_code=204)
    def delete(wid: str, pid: str, oid: str):
        with session() as conn:
            check(conn, wid, pid)
            if not conn.execute("DELETE FROM originals WHERE profile_id=? AND id=?", (pid, oid)).rowcount:
                raise HTTPException(404, "原件不存在。")

    router.include_router(segment_routes(session, check))
    return router
