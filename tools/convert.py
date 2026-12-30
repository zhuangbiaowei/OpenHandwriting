"""Convert authorized local source records to Studio ZIPs, without network access."""
import argparse
import json
import os
import re
import struct
import tempfile
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi.testclient import TestClient
from PIL import Image

from backend.annotations import scripts
from backend.datasets import dump, unique_object, LIMIT
from backend.main import create_app
from backend.originals import MAX_PIXELS

LANG = dict(casia="zh-CN", iam="en", hands="ja", aihub="ko", khatt="ar")


def token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,59}", value):
        raise ValueError("需要 1 至 60 位编号，首位为字母或数字")
    return value


def local(root, name):
    p = (root / name).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise ValueError("输入文件不存在或越出索引目录")
    return p


def gnt(path):
    with path.open("rb") as f:
        while header := f.read(10):
            size, tag, w, h = struct.unpack("<I2sHH", header)
            if not 0 < w*h <= MAX_PIXELS or size != 10 + w*h:
                raise ValueError("GNT 尺寸或长度错误")
            raw = f.read(w*h)
            if len(raw) != w*h:
                raise ValueError("GNT 记录截断")
            yield tag.rstrip(b"\0").decode("gbk"), Image.frombytes("L", (w,h), raw)


def enclosing(boxes):
    if not boxes:
        raise ValueError("缺少定位框")
    return [fn(values) for fn, values in zip((min,min,max,max), zip(*boxes, strict=True), strict=True)]


def iam(path):
    form = ET.parse(path).getroot()
    regions, texts = [], []
    for line in form.findall(".//handwritten-part/line"):
        words = []
        for word in line.findall("word"):
            boxes = []
            for c in word.findall("cmp"):
                x,y,w,h = (int(c.attrib[k]) for k in ("x","y","width","height"))
                boxes.append([x,y,x+w,y+h])
            words.append((word.attrib["text"], enclosing(boxes)))
        texts.append(line.attrib["text"])
        parent = len(regions)+1
        regions.append(("line", texts[-1], enclosing([b for _,b in words]), 0))
        regions.extend(("word", t, b, parent) for t,b in words)
    return form.attrib["writer-id"], "\n".join(texts), regions


def records(root, kind, r):
    key = token(r["id"])
    writer = r.get("writer")
    if kind == "casia":
        for i,(text,im) in enumerate(gnt(local(root,r["gnt"])),1):
            yield f"{key}-{i}",writer,text,im,[("character",text,[0,0,*im.size],0)]
        if local(root,r["gnt"]).stat().st_size == 0:
            raise ValueError("空 GNT")
        return
    if kind == "hands":
        yield key,writer,r["text"],None,[]
        return
    regions = []
    if kind == "iam":
        actual,text,regions = iam(local(root,r["xml"]))
        if writer is not None and writer != actual:
            raise ValueError("书写者与 IAM XML 不一致")
        writer = actual
    elif kind == "aihub":
        labels = json.loads(local(root,r["label"]).read_text("utf-8-sig"), object_pairs_hook=unique_object)
        for item in labels["BBox" if "BBox" in labels else "bbox"]:
            xs,ys = item["x"],item["y"]
            if len(xs) != len(ys) or len(xs)<2:
                raise ValueError("顶点不完整")
            regions.append(("word",item["data"],[min(xs),min(ys),max(xs),max(ys)],0))
        text = " ".join(t for _,t,_,_ in regions)
    else:
        text = local(root,r["txt"]).read_text("utf-8-sig").rstrip("\r\n")
    with Image.open(local(root,r["image"])) as im:
        if im.width*im.height > MAX_PIXELS or getattr(im,"n_frames",1)!=1 or im.getexif().get(274,1)!=1:
            raise ValueError("需要正向单帧图片，最多 3200 万像素")
        if kind == "khatt":
            regions.append(("line",text,[0,0,*im.size],0))
        yield key,writer,text,im.convert("RGB"),regions


def convert(kind, index, output, consent, batch=500):
    if not 1 <= batch <= 1000:
        raise ValueError("单包页数应在 1 至 1000 之间")
    index,output = Path(index).resolve(),Path(output).absolute()
    root = index.parent
    if output.exists():
        raise FileExistsError(output)
    seen = set()
    pages = packages = 0
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        dest = Path(temp)/"result"
        dest.mkdir(mode=0o700)
        with TestClient(create_app(Path(temp)/"db")) as client:
            rows, assets = [], {}

            def flush():
                nonlocal packages
                packages += 1
                path = dest/f"{kind}-{packages:05}.zip"
                manifest = "".join(dump(row)+"\n" for row in rows).encode()
                if len(manifest)+sum(map(len,assets.values())) > LIMIT:
                    raise ValueError("包过大，请减小 --batch")
                with ZipFile(path,"w",ZIP_DEFLATED) as z:
                    z.writestr("manifest.jsonl",manifest)
                    for name,data in assets.items():
                        z.writestr(name,data)
                result = client.post("/api/writers/datasets/import?commit=true",
                                     content=path.read_bytes(),headers={"Content-Type":"application/octet-stream"})
                if result.status_code != 200:
                    raise ValueError(f"第 {packages} 包预检失败 {result.text[:250]}，可尝试减小 --batch")
                rows.clear()
                assets.clear()

            with index.open(encoding="utf-8-sig") as src:
                for n,line in enumerate(src,1):
                    try:
                        r = json.loads(line, object_pairs_hook=unique_object)
                        for key,writer,text,im,regions in records(root,kind,r):
                            sid = f"{kind}-{key}"
                            if "__r" in sid or sid in seen:
                                raise ValueError("重复页面编号或含保留串 __r")
                            seen.add(sid)
                            row = dict(version="0.1.0",sample_id=sid,page_id=sid,writer_id=kind+"-"+token(writer),
                                       language=LANG[kind],style=kind,text=text,scripts=scripts(text),
                                       granularity="page",reviewed=False,split="pending",consent_ref=token(consent))
                            if im is None:
                                row.update(source="tablet",trajectory=r["trajectory"],region_px=[0,0,r["width"],r["height"]])
                            else:
                                buf = BytesIO()
                                im.save(buf,"PNG")
                                data = buf.getvalue()
                                if assets and sum(map(len,assets.values()))+len(data)>LIMIT*0.8:
                                    flush()
                                row.update(source="scan",image=sid+".png",region_px=[0,0,*im.size])
                                assets[row["image"]] = data
                            rows.append(row)
                            for j,(level,label,box,parent) in enumerate(regions,1):
                                rows.append(dict(row,sample_id=f"{sid}__r{j}",parent_id=f"{sid}__r{parent}" if parent else sid,
                                                 granularity=level,text=label,scripts=scripts(label),region_px=box))
                            pages += 1
                            if pages % batch == 0 or (im is None and len(rows) >= 5):
                                flush()
                    except (ValueError, KeyError, TypeError, OSError, struct.error, ET.ParseError) as exc:
                        raise ValueError(f"索引第 {n} 行 {exc}") from exc
            if rows:
                flush()
            if not pages:
                raise ValueError("没有有效样本")
        os.rename(dest,output)
    return pages, packages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=LANG)
    parser.add_argument("index",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--consent",required=True)
    parser.add_argument("--batch",type=int,default=500)
    try:
        print("页面数、包数",convert(**vars(parser.parse_args())))
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
