"""Build a balanced A/B ballot and private diagnostics for OH-023."""
import argparse
import hashlib
import json
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from preference import image_data
from sdt_compare import overlap
from sdt_pen import components


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def previous_rejections(baseline, votes, text):
    if not votes:
        return set()
    page = (baseline/"OH-022.html").read_text(encoding="utf-8")
    prior = json.JSONDecoder().raw_decode(page.split("const data=",1)[1])[0]
    data = read(votes)
    if (data["id"] != prior["id"] or "".join(r["char"] for r in prior["rows"]) != text
            or len(data["votes"]) != len(text) or not all(i in (-1,0,1,2) for i in data["votes"])):
        raise ValueError("Mismatched or incomplete OH-022 ballot")
    return {c for c,i in zip(text,data["votes"]) if i == -1}


def summarize(rows):
    if not rows:
        return None
    delta = np.array([r["dynamic"]-r["fixed"] for r in rows])
    return {"n":len(rows), "higher":int((delta>0).sum()), "lower":int((delta<0).sum()),
            "change":float(delta.mean()),
            **{k:float(np.mean([r[k] for r in rows])) for k in ("fixed","dynamic")}}


def compare(baseline, run, samples, white_ink, votes=None):
    meta = read(baseline/"run.json")
    text = meta["held"]
    selection = read(run/"selection.json")
    pool = set(meta["refs"] + meta["training"])
    if set(text) != set(selection) or set(text) & pool:
        raise ValueError("Incomplete split or target leakage")
    rejected = previous_rejections(baseline,votes,text)
    first = text[0]+".png"
    if (baseline/"mean"/first).read_bytes() != (run/"control"/first).read_bytes():
        raise ValueError("Baseline control could not be reproduced")
    rng = random.Random(23)
    sides = [i%2 for i in range(len(text))]
    rng.shuffle(sides)
    cards, rows = [], []
    for c, side in zip(text,sides):
        refs = [r["char"] for r in selection[c]]
        if len(refs)!=8 or len(set(refs))!=8 or not set(refs)<=pool:
            raise ValueError("Invalid references")
        raw = Image.open(samples/(c+".png")).convert("L")
        original = raw if white_ink else ImageOps.invert(raw)
        entry = dict(char=c, rejected=c in rejected, original_parts=components(original),
                     matched=any(r["same_slot"] for r in selection[c]))
        images = []
        for name,folder in [("fixed",baseline/"mean"),("dynamic",run/"dynamic")]:
            mask = ImageOps.crop(ImageOps.invert(Image.open(folder/(c+".png")).convert("L")),3)
            images.append(image_data(mask))
            entry[name] = overlap(original,mask)
            entry[name+"_parts"] = components(mask)
        rows.append(entry)
        cards.append(dict(char=c,orig=image_data(original),options=images[::-1] if side==0 else images,
                          dynamic=side,refs="".join(refs),matched=entry["matched"],rejected=entry["rejected"]))
    report = dict(all=summarize(rows),same_slot=summarize([r for r in rows if r["matched"]]),
                  fallback=summarize([r for r in rows if not r["matched"]]),
                  rejected=summarize([r for r in rows if r["rejected"]]), rows=rows)
    return cards,report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("baseline","run","samples"):
        p.add_argument(name,type=Path)
    p.add_argument("--white-ink",action="store_true")
    p.add_argument("--votes",type=Path)
    a = p.parse_args()
    cards,report = compare(a.baseline,a.run,a.samples,a.white_ink,a.votes)
    identity = hashlib.sha256(json.dumps(cards).encode()).hexdigest()[:20]
    data = json.dumps(dict(id=identity,cards=cards)).replace("<",r"\u003c")
    html = Path(__file__).with_name("structure.html").read_text(encoding="utf-8")
    (a.run/"OH-023.html").write_text(html.replace("/*PAYLOAD*/",data),encoding="utf-8")
    (a.run/"metrics.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print({k:v for k,v in report.items() if k!="rows"})
