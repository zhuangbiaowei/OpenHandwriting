"""Non-destructive, full-resolution segmentation recipes for original scans."""
import json
import math
from io import BytesIO
from .annotations import check_removed
from .ocr import SLOTS, suggest
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from PIL import Image, ImageFilter, ImageOps
from pydantic import BaseModel, ConfigDict, Field

HEADERS = {"Cache-Control": "no-store"}
Box = tuple[int, int, int, int]


def migrate_segments(conn):
    conn.execute("""CREATE TABLE segments (
        original_id TEXT PRIMARY KEY REFERENCES originals(id) ON DELETE RESTRICT,
        revision INTEGER NOT NULL, recipe TEXT NOT NULL)""")
    conn.execute("UPDATE studio_meta SET value='5' WHERE key='db_version'")


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Settings(Model):
    angle: float = Field(0, ge=-360, le=360)
    mode: Literal["color", "gray", "binary"] = "color"
    threshold: int = Field(155, ge=1, le=254)
    contrast: bool = False
    denoise: bool = False


class Region(Model):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    kind: Literal["line", "word", "character"]
    parent: str | None = None
    box: Box


class Recipe(Model):
    revision: int = Field(ge=0)
    settings: Settings
    crop: Box | None = None
    regions: list[Region] = Field(max_length=2000)


def geometry(image, angle):
    # Coordinates describe pixel edges. Invert clockwise rotation about the centre.
    w, h = image.size
    exif = image.getexif().get(274, 1)
    W, H = (h, w) if exif in (5, 6, 7, 8) else (w, h)
    t = math.radians(angle)
    c, s = round(math.cos(t), 14), round(math.sin(t), 14)
    a = math.ceil(abs(c)*W + abs(s)*H)
    b = math.ceil(abs(s)*W + abs(c)*H)
    if a*b > 64000000:
        raise HTTPException(413, "旋转后画布过大，请减小角度。")
    matrix = (c, s, (W-c*a-s*b)/2, -s, c, (H+s*a-c*b)/2)

    def project(x, y):
        u, v = c*x+s*y+matrix[2], -s*x+c*y+matrix[5]
        return {2: (w-u,v), 3: (w-u,h-v), 4: (u,h-v), 5: (v,u),
                6: (v,h-u), 7: (w-v,h-u), 8: (w-v,u)}.get(exif, (u,v))

    def original_box(box):
        l, top, r, bottom = box
        corners = [project(x,y) for x in (l,r) for y in (top,bottom)]
        xs, ys = zip(*corners)
        bounds = [max(0,math.floor(min(xs))), max(0,math.floor(min(ys))),
                  min(w,math.ceil(max(xs))), min(h,math.ceil(max(ys)))]
        if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
            raise HTTPException(422, "选区落在旋转后的空白边缘。")
        return bounds

    return (a,b), matrix, original_box


def describe(image, recipe):
    size, _, project = geometry(image, recipe.settings.angle)
    page = (0, 0, *size)
    crop = recipe.crop or page

    def check(box, parent):
        if not (parent[0] <= box[0] < box[2] <= parent[2] and
                parent[1] <= box[1] < box[3] <= parent[3]):
            raise HTTPException(422, "选区为空或超出上级范围。")

    check(crop, page)
    by_id = {r.id: r for r in recipe.regions}
    if len(by_id) != len(recipe.regions):
        raise HTTPException(422, "选区编号重复。")
    levels = ["line", "word", "character"]
    mapped = {}
    for region in recipe.regions:
        parent = by_id.get(region.parent)
        if region.parent is not None and (
                not parent or levels.index(parent.kind) >= levels.index(region.kind)):
            raise HTTPException(422, "父级选区不存在或层级错误。")
        check(region.box, parent.box if parent else crop)
        mapped[region.id] = project(region.box)
    return {"recipe": recipe.model_dump(), "size": size, "crop_px": project(crop),
            "region_px": mapped}


def render(image, settings, box=None, preview=False):
    size, matrix, _ = geometry(image, settings.angle)
    img = ImageOps.exif_transpose(image)
    if "A" in img.getbands() or "transparency" in img.info:
        rgba = img.convert("RGBA")
        img = Image.new("RGB", rgba.size, "white")
        img.paste(rgba, mask=rgba.getchannel("A"))
    img = img.convert("RGB" if settings.mode == "color" else "L")
    img.info.clear()
    if settings.angle:
        img = img.transform(size, Image.Transform.AFFINE, matrix,
                            Image.Resampling.BILINEAR, fillcolor="white")
    if settings.denoise:
        img = img.filter(ImageFilter.MedianFilter(3))
    if settings.contrast:
        img = ImageOps.autocontrast(img)
    if settings.mode == "binary":
        img = img.point(lambda v: 255 if v >= settings.threshold else 0)
    if box:
        img = img.crop(box)
    if preview:
        img.thumbnail((2000, 2000))
    buf = BytesIO()
    img.save(buf, "PNG")
    return Response(buf.getvalue(), media_type="image/png",
                    headers={**HEADERS, "X-Width": str(size[0]), "X-Height": str(size[1])})


def segment_routes(session, check):
    router = APIRouter(prefix="/{oid}/segments")

    def read(conn, wid, pid, oid):
        check(conn, wid, pid)
        row = conn.execute("""SELECT o.image,s.recipe FROM originals o LEFT JOIN segments s
            ON o.id=s.original_id WHERE o.id=? AND o.profile_id=?""", (oid,pid)).fetchone()
        if not row:
            raise HTTPException(404, "原件不存在。")
        recipe = Recipe.model_validate_json(row["recipe"]) if row["recipe"] else Recipe(
            revision=0, settings=Settings(), regions=[])
        return Image.open(BytesIO(row["image"])), recipe

    @router.get("")
    def get(wid: str, pid: str, oid: str, response: Response):
        with session() as conn:
            image, recipe = read(conn,wid,pid,oid)
        response.headers.update(HEADERS)
        return describe(image, recipe)

    @router.post("/preview")
    def preview(wid: str, pid: str, oid: str, settings: Settings):
        with session() as conn:
            image, _ = read(conn,wid,pid,oid)
        return render(image, settings, preview=True)

    @router.post("/suggest")
    def suggestions(wid: str, pid: str, oid: str, response: Response, revision: int,
                    region: str | None = None, layout: bool = False, preview: Recipe | None = None):
        response.headers.update(HEADERS)
        if not SLOTS.acquire(blocking=False):
            raise HTTPException(429, "识别任务繁忙，请稍后重试。")
        try:
            with session() as conn:
                image, saved = read(conn,wid,pid,oid)
                language = conn.execute("SELECT language FROM profiles WHERE profile_id=?", (pid,)).fetchone()[0]
            if saved.revision != revision or (preview and preview.revision != revision):
                raise HTTPException(409, "切分已变化，请重新打开。")
            recipe = preview or saved
            size = describe(image,recipe)["size"]
            box = recipe.crop or [0,0,*size]
            mode = "layout" if layout else "page"
            if region is not None:
                selected = next((item for item in recipe.regions if item.id==region),None)
                if not selected:
                    raise HTTPException(404, "选区不存在。")
                box,mode = selected.box,selected.kind
            return suggest(render(image,recipe.settings,box).body,language,box,mode)
        finally:
            SLOTS.release()

    @router.put("")
    def save(wid: str, pid: str, oid: str, recipe: Recipe):
        with session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            image, old = read(conn,wid,pid,oid)
            if old.revision != recipe.revision:
                raise HTTPException(409, "切分已在其他窗口修改，请重新打开。")
            recipe.revision += 1
            result = describe(image, recipe)
            check_removed(conn, oid, {"r-" + r.id for r in recipe.regions})
            conn.execute("INSERT OR REPLACE INTO segments VALUES(?,?,?)",
                         (oid, recipe.revision, recipe.model_dump_json()))
        return result

    @router.delete("", status_code=204)
    def clear(wid: str, pid: str, oid: str, revision: int):
        with session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            read(conn,wid,pid,oid)
            check_removed(conn, oid, set())
            if not conn.execute("DELETE FROM segments WHERE original_id=? AND revision=?",
                                (oid,revision)).rowcount:
                raise HTTPException(409, "切分记录已改变，请重新打开。")

    @router.get("/png")
    def export(wid: str, pid: str, oid: str, region: str | None = None):
        with session() as conn:
            image, recipe = read(conn,wid,pid,oid)
        box = recipe.crop
        if region is not None:
            box = next((r.box for r in recipe.regions if r.id == region), None)
            if box is None:
                raise HTTPException(404, "选区不存在。")
        return render(image,recipe.settings,box)

    return router
