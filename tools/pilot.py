"""Build synthetic fixtures or check a private OH-012 collection against its frozen prompts."""
import argparse
import csv
import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from tempfile import TemporaryDirectory

from backend.annotations import scripts
from backend.datasets import dump, unpack, LIMIT
from backend.main import create_app


def fixture(plan, output, fonts):
    cjk = fonts / "opentype/noto/NotoSansCJK-Regular.ttc"
    latin = fonts / "truetype/noto/NotoSans-Regular.ttf"
    arabic = fonts / "truetype/noto/NotoSansArabic-Regular.ttf"
    rows, assets = [], {}
    for lang, spec in plan.items():
        font = ImageFont.truetype(str({"en":latin,"ar":arabic}.get(lang,cjk)),30,
                                  index={"zh":2,"ko":1}.get(lang,0))
        for split in ("reference","test"):
            for n,lines in enumerate(spec[split]["pages"],1):
                sid = f"synthetic-{lang}-{split}-{n}"
                text = "\n".join(lines)
                im = Image.new("RGB",(1800,80*len(lines)+60),"white")
                draw = ImageDraw.Draw(im)
                draw.text((15,5),"SYNTHETIC / OH-012",fill="gray")
                page = dict(version="0.1.0",sample_id=sid,page_id=sid,writer_id="synthetic-"+lang,
                            language=lang,style="synthetic-print",scripts=scripts(text),text=text,
                            source="scan",image="images/"+sid+".png",consent_ref="synthetic-only",split=split,
                            region_px=[0,0,*im.size],granularity="page",reviewed=True)
                rows.append(page)
                for i,line in enumerate(lines):
                    y = 50+i*80
                    opts = dict(font=font,anchor="rm" if lang=="ar" else "lm",
                                direction="rtl" if lang=="ar" else "ltr")
                    pos = (1780 if lang=="ar" else 20,y+40)
                    a,b,c,d = draw.textbbox(pos,line,**opts)
                    if a<0 or b<y or c>1800 or d>y+80:
                        raise ValueError(f"{sid}: text overflow")
                    draw.text(pos,line,fill="black",**opts)
                    rows.append(dict(page,parent_id=sid,sample_id=f"{sid}-{i}",text=line,
                                     scripts=scripts(line),region_px=[0,y,1800,y+80],granularity="line"))
                buf = BytesIO()
                im.save(buf,"PNG")
                assets[page["image"]] = buf.getvalue()
    with ZipFile(output,"x",ZIP_DEFLATED) as z:
        z.writestr("manifest.jsonl","".join(dump(r)+"\n" for r in rows))
        for name,data in assets.items():
            z.writestr(name,data)
    return len(assets),len(rows)


def normalized(text):
    return " ".join(unicodedata.normalize("NFC",text).split())


def audit(plan, roster, packages):
    slots = {f"{lang}{i:02}":lang for lang,spec in plan.items() for i in range(1,spec["target"]+1)}
    writers, occupied = {}, set()
    for entry in roster:
        if entry["approved"] != "yes":
            continue
        slot,lang,wid,ref = (entry[k].strip() for k in ("slot","language","writer_id","consent_ref"))
        if (slots.get(slot)!=lang or slot in occupied or not ref or not wid or wid in writers
                or wid.startswith("synthetic-") or ref=="synthetic-only"):
            raise ValueError("授权名册缺项、重复、语言不符或含合成记录")
        occupied.add(slot)
        writers[wid] = (slot,lang,ref)
    found = defaultdict(Counter)
    seen,ids = set(),set()
    with TemporaryDirectory() as tmp, TestClient(create_app(Path(tmp))) as client:
        for path in packages:
            if path.stat().st_size > LIMIT:
                raise ValueError("单包超过 128 MiB")
            raw = path.read_bytes()
            rows,assets,_ = unpack(raw)
            for r in rows:
                if r["sample_id"] in ids:
                    raise ValueError("跨包重复样本编号")
                ids.add(r["sample_id"])
                slot,lang,ref = writers.get(r["writer_id"],(None,None,None))
                if not slot or lang != ("zh" if r["language"]=="zh-CN" else r["language"]) or ref!=r["consent_ref"]:
                    raise ValueError("样本与授权名册不符")
                if not r["reviewed"] or r["split"] not in ("reference","test"):
                    raise ValueError("仅接受已校对的参考和评测页")
                if r["granularity"]!="page":
                    continue
                data = assets[r["image"]] if "image" in r else dump(r["trajectory"]).encode()
                digest = hashlib.sha256(data).digest()
                if digest in seen:
                    raise ValueError("重复原件或轨迹")
                seen.add(digest)
                found[slot,r["split"]][normalized(r["text"])] += 1
            result = client.post("/api/writers/datasets/import?commit=true",content=raw,
                                 headers={"Content-Type":"application/octet-stream"})
            if result.status_code!=200:
                raise ValueError("Studio 试导入失败，请单独预检输入包")
    report = {}
    for lang,spec in plan.items():
        missing = {}
        for slot,language in slots.items():
            if language!=lang:
                continue
            for split in ("reference","test"):
                expected = Counter(normalized("\n".join(p)) for p in spec[split]["pages"])
                actual = found[slot,split]
                if actual-expected:
                    raise ValueError(f"{slot} {split} 页重复、错组或转写不匹配")
                if expected-actual:
                    missing.setdefault(slot,{})[split] = sum((expected-actual).values())
        report[lang] = dict(target=spec["target"],complete=spec["target"]-len(missing),missing=missing)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit",type=Path)
    modes = parser.add_subparsers(dest="mode",required=True)
    demo = modes.add_parser("fixture")
    demo.add_argument("output",type=Path)
    demo.add_argument("--fonts",type=Path,default=Path("/usr/share/fonts"))
    modes.add_parser("audit").add_argument("packages",nargs="*",type=Path)
    args = parser.parse_args()
    plan = json.loads((args.kit/"plan.json").read_text("utf8"))
    try:
        if args.mode=="fixture":
            print("Synthetic pages, rows:",fixture(plan,args.output,args.fonts))
        else:
            with (args.kit/"roster.csv").open(encoding="utf-8-sig",newline="") as f:
                report = audit(plan,csv.DictReader(f),args.packages)
            print(json.dumps(report,indent=2))
            if any(item["missing"] for item in report.values()):
                raise SystemExit(1)
    except (ValueError,OSError,HTTPException) as exc:
        parser.error(str(exc))
