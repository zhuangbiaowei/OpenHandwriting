"""OH-016 offline, replayable generation benchmark. Run with python -m tools.benchmark."""
import argparse
import base64
import hashlib
import json
import os
import platform
import sqlite3
import sys
import time
import unicodedata
from zipfile import BadZipFile
from collections import Counter
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import regex
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

from backend.datasets import LIMIT, unpack
from backend.main import create_app
from backend.recompose import units
from tools.validate import unique_object

ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique_object)


def write(path, obj):
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    writer_id: str
    language: str
    style: str
    text: str = Field(min_length=1,max_length=300)


def lock(raw, cases, seeds):
    rows, _, _ = unpack(raw)
    if any(r["split"]!="reference" or not r["reviewed"] for r in rows):
        raise ValueError("仅允许已确认的 reference 包，请单独导出参考页")
    pages = [r for r in rows if r["granularity"]=="page"]
    profiles = {(r["writer_id"],r["language"],r["style"]) for r in pages}
    if not isinstance(cases,list) or not cases or len(cases)>1000:
        raise ValueError("需要 1–1000 条用例")
    if not isinstance(seeds,list) or not 1<=len(seeds)<=10 or any(
            type(s)!=int or not 0<=s<=9999 for s in seeds) or len(set(seeds))!=len(seeds):
        raise ValueError("需要 1–10 个不同的整数种子，范围 0–9999")
    ids=set()
    for value in cases:
        c=Case.model_validate(value)
        if c.id in ids or (c.writer_id,c.language,c.style) not in profiles:
            raise ValueError("用例编号重复或未找到指定档案")
        ids.add(c.id)
        tokens=units(c.text,c.language)
        if not 1<=sum(not t.isspace() for t in tokens)<=80:
            raise ValueError("目标必须包含 1–80 个非空单元")
    frozen=dict(format=1,reference_sha256=digest(raw),seeds=seeds,cases=cases,
                pages=[r["page_id"] for r in pages])
    frozen["spec_sha256"]=digest(json.dumps(frozen,sort_keys=True).encode())
    return frozen


def machine():
    cpu=platform.processor() or platform.machine()
    info=Path("/proc/cpuinfo")
    if info.exists():
        cpu=next((line.split(":",1)[1].strip() for line in info.read_text().splitlines()
                  if line.startswith("model name") and ":" in line),cpu)
    files=sorted((ROOT/"backend").glob("*.py"))+[Path(__file__),ROOT/"tools/validate.py",ROOT/"schemas/sample.schema.json"]
    return dict(engine="OH-015",device="CPU",cpu=cpu,logical_cpus=os.cpu_count(),
                platform=platform.platform(),python=platform.python_version(),sqlite=sqlite3.sqlite_version,
                packages={p:version(p) for p in ("Pillow","regex","fastapi","httpx","pydantic")},
                code_sha256=digest(b"".join(p.name.encode()+p.read_bytes() for p in files)))


def peak():
    if sys.platform not in ("linux","darwin"):
        return None
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024)


def errors(expected, actual):
    # Levenshtein on NFC grapheme clusters. Prefer substitutions on equal cost.
    a,b=[regex.findall(r"\X",unicodedata.normalize("NFC",s)) for s in (expected,actual)]
    prev=[(j,0,0,j) for j in range(len(b)+1)]
    for i,x in enumerate(a,1):
        line=[(i,0,i,0)]
        for j,y in enumerate(b,1):
            if x==y:
                line.append(prev[j-1])
            else:
                options=[]
                for v,k in ((prev[j-1],1),(prev[j],2),(line[-1],3)):
                    item=list(v)
                    item[0]+=1
                    item[k]+=1
                    options.append(tuple(item))
                line.append(min(options,key=lambda v:v[0]))
        prev=line
    edits,s,d,ins=prev[-1]
    return dict(length=len(a),edits=edits,substitutions=s,deletions=d,insertions=ins)


def summarize(rows):
    summary=[]
    groups={(r["language"],w) for r in rows for w in (None,r["writer_id"])}
    for lang,writer in sorted(groups,key=lambda g:(g[0],g[1] or "")):
        group=[r for r in rows if r["language"]==lang and (writer is None or writer==r["writer_id"])]
        stats=Counter()
        for r in group:
            stats.update(r.get("review",{}))
        total=sum(r["total"] for r in group)
        generated=sum(r["status"]=="generated" for r in group)
        times=sorted(r["ms"] for r in group)
        summary.append(dict(language=lang,writer_id=writer,writers=len({r["writer_id"] for r in group}),
            attempts=len(group),generated=generated,render_rate=generated/len(group),
            failures=dict(Counter(r["status"] for r in group if r["status"]!="generated")),
            unit_match=sum(r["matched"] for r in group)/total,
            p50_ms=times[(len(times)-1)//2],p95_ms=times[(95*len(times)-1)//100],
            reviewed=sum("review" in r for r in group),counts=dict(stats),
            cer=stats["edits"]/stats["length"] if stats["length"] else None,
            verified_exact=sum(r.get("review",{}).get("edits")==0 for r in group)))
    return summary


def attempt(client, url, case, seed, dest, number):
    record=dict(case,seed=seed,attempt=number,matched=0,
                total=sum(not t.isspace() for t in units(case["text"],case["language"])))
    start=time.perf_counter()
    response=client.post(url,json=dict(text=case["text"],seed=seed,include_local=False))
    record["ms"]=round((time.perf_counter()-start)*1000,3)
    if response.status_code!=200:
        record.update(status=f"http_{response.status_code}",detail=response.text[:300])
        return record
    data=response.json()
    record.update(matched=data["matched"],missing=data["missing"])
    if data["missing"]:
        record.update(status="missing")
    else:
        png=base64.b64decode(data["png"],validate=True)
        filename=f"page-{number:05d}.png"
        (dest/filename).write_bytes(png)
        record.update(status="generated",image=filename,sha256=digest(png),trace=data["trace"])
    return record


def run(raw, spec, dest):
    if lock(raw,spec["cases"],spec["seeds"])!=spec:
        raise ValueError("参考包或评测配置与冻结清单不一致")
    if dest.exists():
        raise FileExistsError(dest)
    env=machine()
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out=Path(tmp)/"report"
        out.mkdir(mode=0o700)
        rows=[]
        with TestClient(create_app(Path(tmp)/"studio"),raise_server_exceptions=False) as client:
            start=time.perf_counter()
            imported=client.post("/api/writers/datasets/import?commit=true",content=raw,
                                 headers={"Content-Type":"application/octet-stream"})
            if imported.status_code!=200:
                raise ValueError("参考包导入失败 "+imported.text[:200])
            env["import_ms"]=round((time.perf_counter()-start)*1000,3)
            # Studio remaps region IDs on import. Retain original OH-001 IDs in reports.
            with closing(sqlite3.connect(Path(tmp)/"studio"/"studio.sqlite3")) as db:
                sources={(sid,target):meta[0] for sid,details in db.execute(
                    "SELECT original_id,details FROM dataset_meta WHERE original_id IS NOT NULL")
                    for target,meta in json.loads(details).items()}
            paths={}
            for case in spec["cases"]:
                wid=case["writer_id"]
                if wid not in paths:
                    base="/api/writers/"+wid+"/profiles"
                    paths[wid]={(p["language"],p["style"]):base+"/"+p["profile_id"]+"/recompose"
                                for p in client.get(base).json()}
                url=paths[wid][case["language"],case["style"]]
                for seed in spec["seeds"]:
                    result=attempt(client,url,case,seed,out,len(rows)+1)
                    for entry in result.get("trace",[]):
                        sid,target=entry["sid"],entry.pop("target")
                        entry["sample_id"]=sid if target=="page" else sources[sid,target]
                    rows.append(result)
        env["peak_rss_bytes"]=peak()
        write(out/"report.json",dict(spec=spec,environment=env,summary=summarize(rows),results=rows))
        write(out/"review.json",{r["image"]:None for r in rows if "image" in r})
        out.rename(dest)
    return rows


def score(folder):
    report=read(folder/"report.json")
    review=read(folder/"review.json")
    if set(review)!={r["image"] for r in report["results"] if "image" in r}:
        raise ValueError("复核记录与生成结果不一致")
    for r in report["results"]:
        name=r.get("image")
        if not name or review[name] is None:
            continue
        if name!=f"page-{r['attempt']:05d}.png" or digest((folder/name).read_bytes())!=r["sha256"]:
            raise ValueError("复核图片已改变")
        if not isinstance(review[name],str) or len(review[name])>1000:
            raise ValueError("复核内容必须为 1000 字符以内的字符串或 null")
        r["review"]=errors(r["text"],review[name])
    report["summary"]=summarize(report["results"])
    return report


def compare(first, second):
    reports=[read(path/"report.json") for path in (first,second)]
    if reports[0]["spec"]!=reports[1]["spec"]:
        raise ValueError("两次评测的参考包或用例不同")
    spec=reports[0]["spec"]
    expected=[(c["id"],s) for c in spec["cases"] for s in spec["seeds"]]
    for report,folder in zip(reports,(first,second)):
        if [(r["id"],r["seed"]) for r in report["results"]]!=expected:
            raise ValueError("报告缺少用例或顺序不符")
        for i,r in enumerate(report["results"],1):
            if r["status"]=="generated":
                name=f"page-{i:05d}.png"
                if name!=r["image"] or digest((folder/name).read_bytes())!=r["sha256"]:
                    raise ValueError("生成文件已变化")
    changes=[]
    for a,b in zip(reports[0]["results"],reports[1]["results"]):
        fields=[key for key in set(a)|set(b) if key not in ("ms","review") and a.get(key)!=b.get(key)]
        if fields:
            changes.append(dict(id=a["id"],seed=a["seed"],fields=sorted(fields)))
    return dict(attempts=len(expected),changes=changes,
                same_code=reports[0]["environment"]["code_sha256"]==reports[1]["environment"]["code_sha256"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="cmd",required=True)
    for name in ("freeze","run"):
        cmd=commands.add_parser(name)
        cmd.add_argument("reference",type=Path)
        cmd.add_argument("input",type=Path)
        cmd.add_argument("output",type=Path)
        if name=="freeze":
            cmd.add_argument("--seeds",type=int,nargs="+",default=[0,1,2])
    cmd=commands.add_parser("score")
    cmd.add_argument("folder",type=Path)
    cmd.add_argument("output",type=Path)
    cmd=commands.add_parser("compare")
    cmd.add_argument("first",type=Path)
    cmd.add_argument("second",type=Path)
    args=parser.parse_args()
    try:
        if args.cmd=="compare":
            diff=compare(args.first,args.second)
            print(json.dumps(diff,ensure_ascii=False,indent=2))
            if diff["changes"]:
                raise SystemExit(1)
            return
        if args.cmd=="score":
            report=score(args.folder)
            write(args.output,report)
            return
        if args.reference.stat().st_size>LIMIT:
            raise ValueError("参考包超过 128 MiB")
        raw=args.reference.read_bytes()
        data=read(args.input)
        if args.cmd=="freeze":
            write(args.output,lock(raw,data,args.seeds))
        else:
            rows=run(raw,data,args.output)
            print(json.dumps(summarize(rows),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,TypeError,HTTPException,OSError,BadZipFile) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
