"""OH-017 CPU baseline: learn a local nonlinear ink residual from paired reference glyphs."""
import argparse
import hashlib
import random
import sqlite3
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from backend.datasets import LIMIT, unpack
from backend.main import create_app
from backend.recompose import index, tile
from backend.samples import inventory
from tools.benchmark import digest, machine, peak, write

SIZE = 64
FONT_DIR = Path("/usr/share/fonts/opentype/noto")


def supported(c, lang):
    return len(c)==1 and (("가"<=c<="힣") if lang=="ko" else ("一"<=c<="鿿"))


def normalize(mask):
    box=mask.getbbox()
    if not box:
        raise ValueError("空白字形")
    ink=mask.crop(box)
    scale=54/max(ink.size)
    ink=ink.resize(tuple(max(1,round(v*scale)) for v in ink.size),Image.Resampling.LANCZOS)
    result=Image.new("L",(SIZE,SIZE))
    result.paste(ink,((SIZE-ink.width)//2,(SIZE-ink.height)//2))
    return np.asarray(result,dtype=np.float32)/255


class Font:
    def __init__(self,path,lang):
        self.lang=lang
        self.sha=digest(path.read_bytes())
        self.font=ImageFont.truetype(str(path),64,index=1 if lang=="ko" else 2,
                                     layout_engine=ImageFont.Layout.BASIC)
        self.tofu=self.mask(chr(0x10ffff)).tobytes()

    def mask(self,c):
        image=Image.new("L",(100,100))
        ImageDraw.Draw(image).text((50,50),c,font=self.font,fill=255,anchor="mm")
        return image

    def __call__(self,c):
        m=self.mask(c)
        if not supported(c,self.lang) or m.tobytes()==self.tofu:
            raise ValueError(f"内容字体或语言不支持 {c!r}")
        return normalize(m)


def patches(x):
    return np.lib.stride_tricks.sliding_window_view(np.pad(x,2),(5,5)).reshape(-1,25)


class InkModel:
    """Fixed random convolution, ReLU and ridge-trained 1x1 output with a skip connection."""
    def __init__(self,seed):
        rng=np.random.default_rng(seed)
        self.filters=rng.normal(0,0.35,(25,48)).astype("f")
        self.bias=rng.uniform(-1,0,48).astype("f")
        self.seed=seed

    def encode(self,p):
        h=p@self.filters+self.bias
        return np.column_stack((p,np.maximum(h,0)))

    def fit(self,pairs):
        rng=np.random.default_rng(self.seed)
        gram=np.eye(73)*10
        rhs=np.zeros(73)
        for source,truth in pairs:
            idx=rng.choice(SIZE**2,512,replace=False)
            x=self.encode(patches(source)[idx]).astype("d")
            gram+=x.T@x
            rhs+=x.T@(truth-source).ravel()[idx]
        self.weights=np.linalg.solve(gram,rhs).astype("f")
        # Match the reference ink distribution, using training pairs only.
        pred=np.concatenate([self.raw(x).ravel() for x,_ in pairs[:32]])
        target=np.concatenate([y.ravel() for _,y in pairs[:32]])
        bins=np.arange(256)/255
        q=np.searchsorted(np.sort(pred),bins,side="right")/len(pred)
        self.lut=np.quantile(target,q).astype("f")
        self.lut[0]=0
        return self

    def predict(self,x):
        return self.lut[np.rint(self.raw(x)*255).astype("uint8")]

    def raw(self,x):
        delta=self.encode(patches(x))@self.weights
        return np.clip(x+delta.reshape(x.shape),0,1)


def experiment_chars(lang,seed):
    if lang=="ko":
        chars=[chr(0xac00+i) for i in range(11172)]
    else:
        chars=[bytes((a,b)).decode("gb2312") for a in range(0xb0,0xd8)
               for b in range(0xa1,0xff) if (a,b)<=(0xd7,0xf9)]
    random.Random(seed).shuffle(chars)
    return chars


def reference(raw,lang):
    rows,_,_=unpack(raw)
    profiles={(r["writer_id"],r["language"],r["style"]) for r in rows}
    if len(profiles)!=1 or any(r["split"]!="reference" or not r["reviewed"] or
            (r["language"] if r["language"]!="zh" else "zh-CN")!=lang for r in rows):
        raise ValueError("仅允许单作者、单档案、同语言的已确认 reference 包")
    seen=set("".join(r["text"] for r in rows))
    with TemporaryDirectory() as folder, TestClient(create_app(Path(folder))) as client:
        res=client.post("/api/writers/datasets/import?commit=true",content=raw,
                        headers={"Content-Type":"application/octet-stream"})
        if res.status_code!=200:
            raise ValueError("参考包无法导入，请在 Studio 预检")
        with sqlite3.connect(Path(folder)/"studio.sqlite3") as db:
            db.row_factory=sqlite3.Row
            pid=db.execute("SELECT profile_id FROM profiles").fetchone()[0]
            items=[*inventory(db,pid,"originals"),*inventory(db,pid,"ink")]
            catalog=index(items,lang,False)
            masks={c:normalize(tile(db,items[0])) for c,items in catalog.items() if supported(c,lang)}
        db.close()
    if not masks:
        raise ValueError("请先切分并确认单字，或使用每页一个字的在线笔迹")
    return masks,seen


def error(x,y):
    return float(np.mean(np.abs(x-y)))


def image(x):
    return Image.fromarray(np.rint(255*(1-x)).astype("uint8"))


def run(lang,dest,seed=17,budgets=(100,300),count=3000,fonts=FONT_DIR,archive=None,targets=None):
    if dest.exists():
        raise FileExistsError(dest)
    if not 0<=seed<2**32 or not budgets or list(budgets)!=sorted(set(budgets)) or min(budgets)<1:
        raise ValueError("种子或参考量无效")
    start=time.perf_counter()
    source=Font(fonts/"NotoSansCJK-Regular.ttc",lang)
    if archive is None:
        truth=Font(fonts/"NotoSerifCJK-Regular.ttc",lang)
        chars=experiment_chars(lang,seed)
        if count<1 or count+max(budgets)>len(chars):
            raise ValueError("参考与目标数量超过可用字符")
        refs={c:truth(c) for c in chars[:max(budgets)]}
        held=chars[-count:]
        fingerprint=truth.sha
    else:
        if archive.stat().st_size>LIMIT:
            raise ValueError("参考包超过限制")
        raw=archive.read_bytes()
        refs,seen=reference(raw,lang)
        held=list(dict.fromkeys(c for c in targets.read_text("utf-8-sig") if not c.isspace()))
        if not held or len(held)>3000 or any(c in seen or not supported(c,lang) for c in held):
            raise ValueError("目标须为 1–3000 个同语言未见单字，不能在任何参考转写中出现")
        if max(budgets)>len(refs):
            raise ValueError(f"仅有 {len(refs)} 个可用单字，请降低参考量")
        fingerprint=digest(raw)
    keys=sorted(refs)
    random.Random(seed).shuffle(keys)
    env=machine()
    env.update(engine="OH-017-local-residual-v1",numpy=np.__version__,glyph_sha256=digest(Path(__file__).read_bytes()))
    report=dict(language=lang,seed=seed,synthetic=archive is None,source_font=source.sha,
                reference_sha256=fingerprint,targets="".join(held),environment=env,runs=[])
    with TemporaryDirectory(dir=dest.parent) as folder:
        out=Path(folder)/"experiment"
        out.mkdir(mode=0o700)
        models=[]
        pairs=[(source(c),refs[c]) for c in keys[:max(budgets)]]
        for n in budgets:
            t=time.perf_counter()
            model=InkModel(seed).fit(pairs[:n])
            models.append(model.predict)
            report["runs"].append(dict(n=n,reference_chars="".join(keys[:n]),fit_s=time.perf_counter()-t,
                weights_sha256=digest(model.weights.tobytes()+model.lut.tobytes()),predict_s=0.0))
        labels=["content"]+[str(n) for n in budgets]+(["held-out"] if archive is None else [])
        grid=Image.new("L",(16*SIZE,32+len(labels)*SIZE),255)
        draw=ImageDraw.Draw(grid)
        draw.text((8,6),"OH-017 / SYNTHETIC OUTPUT / Rows: "+" | ".join(labels),fill=0,font_size=16)
        errors=[[] for _ in range(len(models)+1)]
        ious=[[] for _ in range(len(models)+1)]
        hashes=[hashlib.sha256() for _ in models]
        for i,c in enumerate(held):
            x=source(c)
            outputs=[x]
            for j,predict in enumerate(models):
                t=time.perf_counter()
                y=predict(x)
                report["runs"][j]["predict_s"]+=time.perf_counter()-t
                outputs.append(y)
                hashes[j].update(image(y).tobytes())
            if archive is None:
                target=truth(c)
                for measures,result in zip(ious,outputs):
                    a,b=result>=0.5,target>=0.5
                    measures.append(float((a&b).sum()/max(1,(a|b).sum())))
                for seq,result in zip(errors,outputs):
                    seq.append(error(result,target))
                outputs.append(target)
            if i<16:
                for j,result in enumerate(outputs):
                    grid.paste(image(result),(i*SIZE,32+j*SIZE))
            if i%256==0:
                atlas=Image.new("L",(16*SIZE,32+16*SIZE),255)
                ImageDraw.Draw(atlas).text((8,6),"OH-017 / SYNTHETIC / "+str(max(budgets)),fill=0,font_size=16)
            atlas.paste(image(outputs[len(models)]),(i%16*SIZE,32+i%256//16*SIZE))
            if i%256==255 or i+1==len(held):
                atlas.save(out/f"atlas-{i//256:03d}.png")
        grid.save(out/"compare.png")
        lookup=index([dict(sid=c,text=c,status="confirmed",split="reference",kind="character",stale=False)
                      for c in keys[:max(budgets)]],lang,False)
        report["recompose_matches"]=sum(c in lookup for c in held)
        report["content_iou"]=float(np.mean(ious[0])) if archive is None else None
        report["content_mae"]=float(np.mean(errors[0])) if archive is None else None
        for j,record in enumerate(report["runs"]):
            record.update(output_sha256=hashes[j].hexdigest(),generated=len(held),
                          iou=float(np.mean(ious[j+1])) if archive is None else None,
                          mae=float(np.mean(errors[j+1])) if archive is None else None)
        report.update(elapsed_s=time.perf_counter()-start,peak_rss_bytes=peak())
        write(out/"report.json",report)
        out.rename(dest)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lang",choices=["zh-CN","ko"])
    parser.add_argument("dest",type=Path)
    parser.add_argument("--fonts",type=Path,default=FONT_DIR)
    parser.add_argument("--seed",type=int,default=17)
    parser.add_argument("--budgets",type=int,nargs="+",default=[100,300])
    parser.add_argument("--count",type=int,default=3000)
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--targets",type=Path)
    args=parser.parse_args()
    if bool(args.archive)!=bool(args.targets):
        parser.error("--archive 和 --targets 必须一起提供")
    try:
        report=run(**vars(args))
        print("content MAE",report["content_mae"])
        for row in report["runs"]:
            print(row["n"],row["generated"],row["mae"])
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
