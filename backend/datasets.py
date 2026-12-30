"""OH-001 dataset interchange. Archives are inspected in memory, never extracted."""
import hashlib
import json
import zlib
import zipfile
from collections import Counter, defaultdict
from io import BytesIO
from typing import Literal
from uuid import uuid4

import regex
from fastapi import APIRouter, HTTPException, Request, Response
from PIL import Image
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from tools.validate import errors, unique_object, finite, SCHEMA
from .annotations import image_targets, scripts
from .originals import inspect_image, MAX_BYTES
from .samples import inventory
from .segments import Recipe, describe

LIMIT = 128 * 1024 * 1024
MANIFEST = 16 * 1024 * 1024
MAX_ROWS = 20000


def migrate_datasets(db):
    db.execute("""CREATE TABLE dataset_meta (
        original_id TEXT UNIQUE REFERENCES originals(id) ON DELETE CASCADE,
        ink_id TEXT UNIQUE REFERENCES ink(id) ON DELETE CASCADE,
        writer TEXT NOT NULL, split TEXT NOT NULL, consent TEXT NOT NULL,
        details TEXT NOT NULL, asset BLOB,
        CHECK ((original_id IS NULL) != (ink_id IS NULL)))""")
    db.execute("UPDATE studio_meta SET value='7' WHERE key='db_version'")


def require(condition, message, code=422):
    if not condition:
        raise HTTPException(code, message)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def parse_manifest(data):
    require(len(data) <= MANIFEST, "清单超过 16 MiB。", 413)
    lines = data.decode("utf-8-sig").split("\n")
    if lines[-1] == "":
        lines.pop()
    require(len(lines) <= MAX_ROWS, "单包最多 20000 条记录。", 413)
    issue = next(errors(lines), None)
    require(not issue, f"OH-001 校验失败：{str(issue)[:240]}")
    rows = [json.loads(line) for line in lines]
    for row in rows:
        for key in ("sample_id", "writer_id", "consent_ref"):
            require(row[key].isprintable(), "编号含控制字符。")
        require(len(row["style"]) <= 80 and len(row["text"]) <= 20000, "风格或转写文字过长。")
        if row["granularity"] == "character" and row["reviewed"]:
            require(regex.fullmatch(r"\X", row["text"]), "已确认的单字记录必须只有一个字素。")
    return rows


def unpack(raw):
    if not raw.startswith(b"PK"):
        return parse_manifest(raw), {}, {}
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        infos = archive.infolist()
        require(len(infos) <= 2002 and sum(i.file_size for i in infos) <= LIMIT,
                "压缩包展开后超过 128 MiB 或条目过多。", 413)
        files = {}
        for info in infos:
            if info.is_dir() and regex.fullmatch(r"(?:[A-Za-z0-9_-]+/)+", info.filename):
                continue
            name = info.filename
            require(name == info.orig_filename and name not in files and
                    regex.fullmatch(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.[a-z0-9]+", name)
                    and (info.external_attr >> 16) & 0o170000 in (0, 0o100000)
                    and not info.flag_bits & 1, "压缩包中存在重复、加密或非法路径。")
            require(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    "请使用标准 ZIP 存储或 Deflate 压缩。")
            require(info.file_size <= (MANIFEST if name in ("manifest.jsonl","studio.json") else MAX_BYTES),
                    "包内文件超限。", 413)
            files[name] = archive.read(info)
        require("manifest.jsonl" in files, "ZIP 根目录缺少 manifest.jsonl。")
        rows = parse_manifest(files.pop("manifest.jsonl"))
        extra = json.loads(files.pop("studio.json", b"{}"), object_pairs_hook=unique_object,
                           parse_float=finite, parse_constant=finite)
        require(isinstance(extra, dict), "studio.json 格式错误。")
        require(set(files) == {r["image"] for r in rows if "image" in r}, "图片缺失或有未引用的文件。")
        return rows, files, extra


def recipe_for(page, children, extra, image):
    # A plain OH-001 manifest uses raw pixel coordinates. Undo EXIF display
    # orientation for Studio's region editor when there is no saved recipe.
    ids = {s["sample_id"]: uuid4().hex for s in children}
    if "recipe" in extra:
        recipe = Recipe.model_validate(extra["recipe"])
        ids = extra["ids"]
        require(set(ids) == {s["sample_id"] for s in children}, "切片 ID 映射不一致。")
    else:
        w,h = image.size
        orientation = image.getexif().get(274,1)
        def oriented(box):
            def point(x,y):
                return {2:(w-x,y),3:(w-x,h-y),4:(x,h-y),5:(y,x),
                        6:(h-y,x),7:(h-y,w-x),8:(y,w-x)}.get(orientation,(x,y))
            l,t,r,b = box
            x,y = point(l,t)
            u,v = point(r,b)
            return [min(x,u),min(y,v),max(x,u),max(y,v)]
        recipe = Recipe(revision=1, settings={}, regions=[
            dict(id=ids[r["sample_id"]],kind=r["granularity"],box=oriented(r["region_px"]),
                 parent=ids.get(r["parent_id"])) for r in children])
    recipe.revision = 1
    mapped = describe(image,recipe)["region_px"]
    by_id = {r.id:r for r in recipe.regions}
    require(len(ids)==len(by_id) and set(ids.values())==set(by_id), "切分记录与清单不匹配。")
    for child in children:
        rid = ids[child["sample_id"]]
        require(by_id[rid].kind==child["granularity"] and
                by_id[rid].parent==ids.get(child["parent_id"]) and
                mapped[rid]==child["region_px"], "切分范围与原图清单不匹配。")
    return recipe,ids


def annotate(db, oid, iid, target, row, geometry):
    db.execute("""INSERT INTO annotations(original_id,ink_id,target,text,note,status,geometry)
        VALUES(?,?,?,?,'',?,?)""", (oid,iid,target,row["text"],
        "confirmed" if row["reviewed"] else "draft", geometry))


def insert_page(db, pid, page, children, files, extra):
    require(isinstance(extra,dict), "附加信息格式错误。")
    sid = page["sample_id"]
    require(not db.execute("SELECT id FROM originals WHERE id=? UNION SELECT id FROM ink WHERE id=?",
                           (sid,sid)).fetchone(), f"页面 {sid} 已存在，未覆盖。",409)
    raw = files.get(page.get("image"))
    require("image" not in page or raw is not None, "图片数据须和清单一起打包为 ZIP。")
    if raw is not None:
        mime,w,h,thumb = inspect_image(raw)
        require(page["region_px"]==[0,0,w,h], "原页尺寸与图片不符。")
        require(page["image"].endswith((".jpg",".jpeg") if mime=="image/jpeg" else (".png",)),
                "扩展名与图片格式不一致。")
    details = {}
    online = "trajectory" in page
    if online:
        require(not set(extra)-{"devices"}, "轨迹附加信息格式错误。")
        lines = page["trajectory"]
        devices = extra.get("devices", ["unknown"]*len(lines))
        require(isinstance(devices,list) and len(devices)==len(lines) and
                all(d in ("mouse","touch","pen","unknown") for d in devices), "轨迹设备信息不匹配。")
        require(len(lines)<=2000 and sum(map(len,lines))<=50000 and lines[-1][-1]["t_ms"]<=86400000,
                "轨迹超过 Studio 的笔画、点数或时长限制。")
        db.execute("""INSERT INTO ink(id,profile_id,text,strokes,points,devices,sample)
            VALUES(?,?,?,?,?,?,?)""",(sid,pid,page["text"],len(lines),sum(map(len,lines)),dump(devices),dump(page)))
        annotate(db,None,sid,"page",page,"")
        details["children"] = children
    else:
        require(not extra or set(extra)=={"recipe","ids"}, "图片附加信息格式错误。")
        recipe,ids = recipe_for(page,children,extra,Image.open(BytesIO(raw)))
        db.execute("""INSERT INTO originals(id,profile_id,filename,source,mime,width,height,size,
            sha256,image,thumbnail) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (sid,pid,page["image"].split("/")[-1],page["source"],mime,w,h,len(raw),
             hashlib.sha256(raw).hexdigest(),raw,thumb))
        if children or "recipe" in extra:
            db.execute("INSERT INTO segments VALUES(?,?,?)",(sid,1,recipe.model_dump_json()))
        _,targets = image_targets(recipe.model_dump_json())
        for item in [page,*children]:
            target = "page" if item is page else "r-"+ids[item["sample_id"]]
            annotate(db,sid,None,target,item,targets[target][1])
            details[target] = [item["sample_id"],item["scripts"],item["text"]]
    db.execute("INSERT INTO dataset_meta VALUES(?,?,?,?,?,?,?)",
               (None if online else sid,sid if online else None,page["writer_id"],page["split"],
                page["consent_ref"],dump(details),raw if online else None))


def guard_split(db,wid,split):
    if split=="pending":
        return
    conflict = ("reference","test") if split=="train" else ("train","train")
    require(not db.execute("SELECT 1 FROM dataset_meta WHERE writer=? AND split IN (?,?)",
                           (wid,*conflict)).fetchone(),"同一书写者不能跨训练集和评测集。",409)


def import_package(session, raw, commit):
    try:
        rows, files, extra = unpack(raw)
        pages = {r["page_id"]:r for r in rows if r["granularity"]=="page"}
        children = defaultdict(list)
        for r in rows:
            if r["granularity"]!="page":
                children[r["page_id"]].append(r)
        require(sum(len(files.get(p.get("image"), b"")) for p in pages.values()) <= LIMIT,
                "引用的原图总量超过 128 MiB。", 413)
        require(set(extra)<=set(pages),"存在无对应页面的附加数据。")
        profiles = {}
        existing = []
        writers = set()
        with session() as db:
            db.execute("BEGIN IMMEDIATE")
            for sid,page in pages.items():
                wid = page["writer_id"]
                guard_split(db,wid,page["split"])
                if wid not in writers:
                    if db.execute("SELECT 1 FROM writers WHERE writer_id=?", (wid,)).fetchone():
                        existing.append(wid)
                    db.execute("INSERT OR IGNORE INTO writers(writer_id,name,notes) VALUES(?,?,'')",
                               (wid,"导入 "+wid[:70]))
                    writers.add(wid)
                key = (wid,page["language"],page["style"])
                if key not in profiles:
                    db.execute("""INSERT OR IGNORE INTO profiles(profile_id,writer_id,language,style,notes)
                        VALUES(?,?,?,?,'')""",(uuid4().hex,*key))
                    profiles[key] = db.execute("""SELECT profile_id FROM profiles
                        WHERE writer_id=? AND language=? AND style=?""",key).fetchone()[0]
                insert_page(db,profiles[key],page,children[sid],files,extra.get(sid,{}))
            if not commit:
                db.rollback()
        return {"existing":existing,"writers":len(writers),"profiles":len(profiles),"pages":len(pages),
                "samples":len(rows),"splits":dict(Counter(p["split"] for p in pages.values())),
                "writer_id":next(iter(pages.values()))["writer_id"],"committed":commit}
    except HTTPException as exc:
        if exc.status_code==409:
            raise HTTPException(409,"页面编号、原件内容或数据分组冲突，整包未写入。") from exc
        raise
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,RecursionError,
            OSError,zlib.error,zipfile.BadZipFile,NotImplementedError,EOFError) as exc:
        raise HTTPException(422,"数据包损坏或格式不受支持，整包未写入。") from exc


class ExportOptions(BaseModel):
    consent: str = Field(default="",pattern=r"^(?:[A-Za-z0-9][A-Za-z0-9_-]{0,95})?$")
    split: Literal["pending","train","reference","test"] = "pending"
    include_pending: bool = False
    token: str = ""


def build_package(db,wid,pid,options):
    profile = db.execute("SELECT * FROM profiles WHERE writer_id=? AND profile_id=?",(wid,pid)).fetchone()
    require(profile,"档案不存在。",404)
    rows, extras, assets, skipped = [], {}, {}, []
    size = 0
    for source in ("originals","ink"):
        online = source=="ink"
        key = "ink_id" if online else "original_id"
        groups = defaultdict(list)
        for item in inventory(db,pid,source):
            groups[item["sid"]].append(item)
        for sid,items in groups.items():
            page = items[0]
            meta = db.execute(f"SELECT * FROM dataset_meta WHERE {key}=?", (sid,)).fetchone()
            details = json.loads(meta["details"]) if meta else {}
            reason = ""
            children_pending = any(not child["reviewed"] for child in details.get("children", []))
            if any(r["status"]=="excluded" for r in items):
                reason = "包含排除项"
            elif any(r["stale"] for r in items):
                reason = "切分变化，须重新校对"
            elif any(not r["text"].strip() for r in items):
                reason = "缺少整页或切片转写"
            elif not options.include_pending and (children_pending or any(r["status"]!="confirmed" for r in items)):
                reason = "尚未全部确认"
            elif not online and not meta and not options.consent:
                reason = "缺少图片授权编号"
            if reason:
                skipped.append({"page":page["name"]+" #"+sid[:8],"reason":reason})
                continue
            split = meta["split"] if meta else options.split
            if any(r["status"]!="confirmed" for r in items):
                split = "pending"
            guard_split(db,wid,split)
            if online:
                ink = db.execute("SELECT sample,devices FROM ink WHERE id=?",(sid,)).fetchone()
                record = json.loads(ink["sample"])
                if record["text"]!=page["text"]:
                    record.update(text=page["text"],scripts=scripts(page["text"]))
                record.update(reviewed=page["status"]=="confirmed",split=split,style=profile["style"])
                extras[sid] = {"devices":json.loads(ink["devices"])}
                if "image" in record:
                    path = "images/"+sid+"."+record["image"].rsplit(".",1)[1]
                    record["image"] = path
                    assets[path] = meta["asset"]
                    size += len(assets[path])
                rows.append(record)
                for child in details.get("children",[]):
                    child.update(split=split,style=profile["style"])
                    if "image" in record:
                        child["image"] = record["image"]
                    rows.append(child)
            else:
                original = db.execute("""SELECT o.image,o.width,o.height,o.mime,s.recipe FROM originals o
                    LEFT JOIN segments s ON o.id=s.original_id WHERE o.id=?""",(sid,)).fetchone()
                path = "images/"+sid+(".png" if original["mime"]=="image/png" else ".jpg")
                assets[path] = original["image"]
                size += len(assets[path])
                ids = {"page":sid}
                mapped = {}
                if original["recipe"]:
                    recipe = Recipe.model_validate_json(original["recipe"])
                    mapped = describe(Image.open(BytesIO(original["image"])),recipe)["region_px"]
                    for region in recipe.regions:
                        target = "r-"+region.id
                        ids[target] = (details[target][0] if target in details else
                            "r-"+hashlib.sha256((sid+":"+region.id).encode()).hexdigest())
                    extras[sid] = {"recipe":recipe.model_dump(),
                                   "ids":{v:k[2:] for k,v in ids.items() if k!="page"}}
                for item in items:
                    target = item["target"]
                    previous = details.get(target)
                    codes = previous[1] if previous and previous[2]==item["text"] else scripts(item["text"])
                    record = dict(version=SCHEMA["properties"]["version"]["const"],sample_id=ids[target],
                        writer_id=wid,language=profile["language"],scripts=codes,style=profile["style"],
                        page_id=sid,granularity=item["kind"],source=item["source"],image=path,
                        region_px=[0,0,original["width"],original["height"]],text=item["text"],
                        reviewed=item["status"]=="confirmed",split=split,
                        consent_ref=meta["consent"] if meta else options.consent)
                    if item["parent"]:
                        record.update(parent_id=ids[item["parent"]],region_px=mapped[target[2:]])
                    rows.append(record)
            require(size<=LIMIT and len(rows)<=MAX_ROWS and len(assets)<=2000,"档案超出单包容量。",413)

    pages = [r for r in rows if r["granularity"]=="page"]
    summary = {"pages":len(pages),"samples":len(rows),"skipped":skipped,
               "splits":dict(Counter(r["split"] for r in pages))}
    if not rows:
        return summary,None
    manifest = ("\n".join(map(dump,rows))+"\n").encode()
    parse_manifest(manifest)
    assets["manifest.jsonl"] = manifest
    assets["studio.json"] = dump(extras).encode()
    require(len(assets["studio.json"])<=MANIFEST and sum(map(len,assets.values()))<=LIMIT,
            "数据包超过容量限制。",413)
    stream = BytesIO()
    with zipfile.ZipFile(stream,"w") as archive:
        for name,body in assets.items():
            archive.writestr(zipfile.ZipInfo(name),body,compress_type=zipfile.ZIP_DEFLATED)
    require(stream.tell()<=LIMIT,"压缩包过大。",413)
    package = stream.getvalue()
    summary["token"] = hashlib.sha256(package).hexdigest()
    summary["bytes"] = len(package)
    return summary,package


def dataset_routes(session):
    router = APIRouter()

    @router.post("/datasets/import")
    async def receive(request:Request, commit:bool=False):
        require(request.headers.get("content-type")=="application/octet-stream","需要二进制请求体。",415)
        raw = bytearray()
        async for chunk in request.stream():
            require(len(raw)+len(chunk)<=LIMIT,"文件超过 128 MiB。",413)
            raw.extend(chunk)
        return await run_in_threadpool(import_package,session,bytes(raw),commit)

    @router.post("/{wid}/profiles/{pid}/dataset")
    def export(wid:str,pid:str,options:ExportOptions):
        with session() as db:
            db.execute("BEGIN")
            summary,package = build_package(db,wid,pid,options)
        if not options.token:
            return summary
        require(package and options.token==summary["token"],"档案内容已变化，请重新预检。",409)
        return Response(package,media_type="application/zip",headers={
            "Cache-Control":"no-store","Content-Disposition":'attachment; filename="OpenHandwriting.zip"'})

    return router
