"""OH-015: local, deterministic recomposition of confirmed handwriting units."""
import base64
import json
import unicodedata
from collections import defaultdict
from io import BytesIO

import regex
from fastapi import APIRouter, HTTPException, Response
from PIL import Image, ImageDraw, ImageOps
from pydantic import BaseModel, Field

from .samples import inventory
from .segments import Recipe, Settings, render


class Request(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    seed: int = Field(default=0, ge=0, le=9999)
    include_local: bool = False


def units(text, language):
    text = unicodedata.normalize("NFC", text.replace("\r\n","\n"))
    if regex.search(r"[\p{Cc}\p{Cf}--[\n]]",text,regex.V1):
        raise HTTPException(422,"请移除控制字符，换行请使用回车。")
    if language in ("en","ar"):
        return regex.findall(r"[\p{L}\p{M}]+(?:['’\-][\p{L}\p{M}]+)*|\X",text)
    return regex.findall(r"\X",text)


def index(rows, lang, allow_local):
    result = defaultdict(list)
    blocked = {r["sid"] for r in rows if r["status"]=="excluded"}
    for r in rows:
        if r["sid"] in blocked or r["status"]!="confirmed" or r["stale"]:
            continue
        if r["split"]!="reference" and not (allow_local and r["split"]=="pending"):
            continue
        if r["kind"] not in ("page","character","word"):
            continue
        parts = units(r["text"].strip(),lang) if not regex.search(r"[\p{Cc}\p{Cf}]",r["text"].strip()) else []
        if len(parts)==1:
            result[parts[0]].append(r)
    return result


def tile(db, row):
    if row["source"]=="canvas":
        sample = json.loads(db.execute("SELECT sample FROM ink WHERE id=?",(row["sid"],)).fetchone()[0])
        strokes = sample["trajectory"]
        points = [p for stroke in strokes for p in stroke]
        x0,y0 = min(p["x"] for p in points),min(p["y"] for p in points)
        scale = 500/max(1,max(p["x"] for p in points)-x0,max(p["y"] for p in points)-y0)
        mask = Image.new("L",(520,520))
        pen = ImageDraw.Draw(mask)
        for stroke in strokes:
            xy = [(10+(p["x"]-x0)*scale,10+(p["y"]-y0)*scale) for p in stroke]
            width = min(18,max(2,round(scale*3)))
            pen.line(xy,255,width=width,joint="curve")
            for x,y in (xy[0],xy[-1]):
                d = width/2
                pen.ellipse((x-d,y-d,x+d,y+d),fill=255)
    else:
        raw,recipe = db.execute("""SELECT o.image,s.recipe FROM originals o LEFT JOIN segments s
            ON s.original_id=o.id WHERE o.id=?""",(row["sid"],)).fetchone()
        saved = Recipe.model_validate_json(recipe) if recipe else Recipe(revision=0,settings=Settings(),regions=[])
        box = saved.crop if row["target"]=="page" else next(
            r.box for r in saved.regions if r.id==row["target"][2:])
        with Image.open(BytesIO(raw)) as original:
            png = render(original,saved.settings,box).body
        with Image.open(BytesIO(png)) as image:
            mask = ImageOps.invert(image.convert("L")).point(lambda v: 0 if v<50 else v)
    bounds = mask.getbbox()
    if not bounds:
        raise HTTPException(422,"选区未检测到深色笔迹，请检查裁切与对比度。")
    mask = mask.crop(bounds)
    token = row["text"].strip()
    w,h = (520,72) if len(token)>1 else (76,72)
    if token in "，。、,.·:;；：'’":
        w,h = 22,24
    factor = min(h/mask.height,w/mask.width)
    return mask.resize((max(1,round(mask.width*factor)),max(1,round(mask.height*factor))),Image.Resampling.LANCZOS)


def compose(db, catalog, tokens, lang, seed):
    rtl = lang=="ar"
    cursors = defaultdict(int)
    cache, trace = {}, []
    x,y = 60,64
    paper = Image.new("RGB",(1400,1960),"white")
    pen = ImageDraw.Draw(paper)
    for token in tokens:
        if token=="\n":
            x,y = 60,y+112
            continue
        if token.isspace():
            x += 38
            continue
        choices = catalog[token]
        row = choices[(seed+cursors[token])%len(choices)]
        cursors[token] += 1
        key = (row["sid"],row["target"])
        if key not in cache:
            cache[key] = tile(db,row)
        glyph = cache[key]
        if x+glyph.width>1340:
            x,y = 60,y+112
        if y+80>1870:
            raise HTTPException(422,"超过单页容量，请分段试写。")
        left = paper.width-x-glyph.width if rtl else x
        top = y+72-glyph.height
        if lang in ("zh","zh-CN","ja","ko") and token not in "，。、,.；：":
            top = y+(72-glyph.height)//2
        paper.paste((26,42,49),(left,top,left+glyph.width,top+glyph.height),glyph)
        trace.append(dict(unit=token,sid=key[0],target=key[1],x=left,y=top))
        x += glyph.width+12
    pen.line((60,1880,1340,1880),fill="#c4cdce",width=2)
    pen.text((60,1896),"OpenHandwriting Studio  /  SYNTHETIC HANDWRITING  /  OH-015",font_size=22,fill="#546a70")
    buf = BytesIO()
    paper.save(buf,"PNG")
    return dict(png=base64.b64encode(buf.getvalue()).decode(),trace=trace)


def routes(session):
    router = APIRouter()

    @router.post("/{wid}/profiles/{pid}/recompose")
    def preview(wid:str,pid:str,request:Request,response:Response):
        response.headers["Cache-Control"]="private, no-store"
        with session() as db:
            db.execute("BEGIN")
            profile = db.execute("SELECT language FROM profiles WHERE writer_id=? AND profile_id=?",(wid,pid)).fetchone()
            if not profile:
                raise HTTPException(404,"档案不存在。")
            lang = profile[0]
            tokens = units(request.text,lang)
            needed = [t for t in tokens if not t.isspace()]
            if not needed or len(needed)>80 or tokens.count("\n")>15:
                raise HTTPException(422,"请输入 1 至 80 个非空单元，最多 16 行。")
            if lang=="ar" and regex.search(r"[\p{N}\p{sc=Latin}]",request.text):
                raise HTTPException(422,"阿拉伯文实验暂不支持数字或拉丁混排。")
            rows = [*inventory(db,pid,"originals"),*inventory(db,pid,"ink")]
            catalog = index(rows,lang,request.include_local)
            missing = list(dict.fromkeys(t for t in needed if t not in catalog))
            result = dict(missing=missing,available=len(catalog),total=len(needed),
                          matched=sum(t in catalog for t in needed))
            if not missing:
                result.update(compose(db,catalog,tokens,lang,request.seed))
            return result

    return router
