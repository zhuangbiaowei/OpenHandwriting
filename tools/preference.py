"""Build an offline per-writer comparison. Inputs and outputs are private."""
import argparse
import base64
import hashlib
import io
import json
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import label
from sdt_compare import normalized

METHODS = ("single0", "single1", "mean", "tuned")
FEATURES = ["aspect", "density", "components", "center_x", "center_y", "tilt", "width_proxy", *METHODS]


def image_data(mask):
    stream = io.BytesIO()
    ImageOps.invert(normalized(mask)).save(stream, "PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


def features(mask):
    """Measure candidates only. Do not use the target manuscript in ranking."""
    a = np.asarray(normalized(mask)) >= 128
    y, x = np.nonzero(a)
    w, h = np.ptp(x)+1, np.ptp(y)+1
    ids, _ = label(a, np.ones((3, 3)))
    components = int(np.count_nonzero(np.bincount(ids.ravel())[1:] >= 6))
    edge = np.count_nonzero(a[1:] != a[:-1]) + np.count_nonzero(a[:,1:] != a[:,:-1])
    return [np.log(w/h), len(x)/(w*h), np.log1p(components), x.mean()/112,
            y.mean()/112, np.mean((x-x.mean())*(y-y.mean()))/800, len(x)/max(1,edge)]


def candidates(folder, c, order, images=True):
    result, values = [], []
    for method in order:
        mask = ImageOps.invert(Image.open(folder/method/(c+".png")).convert("L"))
        mask = ImageOps.crop(mask, 3)
        values.append(features(mask))
        result.append(dict(method=method))
        if images:
            result[-1]["image"] = image_data(mask)
    x = np.array(values)
    z = (x-x.mean(axis=0))/np.maximum(x.std(axis=0), [.13,.05,.4,.04,.04,.12,.5])
    for item, vector in zip(result, z):
        item["x"] = vector.round(6).tolist()+[int(k == item["method"]) for k in METHODS]
    return result


def prior_rows(folder, choices):
    meta = json.loads((folder/"run.json").read_text(encoding="utf-8"))
    page = (folder/"OH-021.html").read_text(encoding="utf-8")
    key, _ = json.JSONDecoder().raw_decode(page.split("const key=",1)[1])
    names = ["单字 · "+c for c in meta["refs"][:2]]+["八字融合","融合＋微调"]
    if len(key) != len(choices) or len(choices) != len(meta["held"]):
        raise ValueError("Expected one OH-021 answer per row")
    rows = []
    for c, labels, vote in zip(meta["held"], key, choices, strict=True):
        if sorted(labels) != sorted(names) or vote not in "ABCD":
            raise ValueError("Unexpected prior ballot")
        order = [METHODS[names.index(name)] for name in labels]
        rows.append(dict(char=c, options=candidates(folder,c,order,False), vote="ABCD".index(vote)))
    return rows


def build(run, samples, prior, choices, white_ink, seed):
    meta = json.loads((run/"run.json").read_text(encoding="utf-8"))
    old = prior_rows(prior, choices)
    targets = meta["held"]
    if (len(targets)!=30 or len(set(targets))!=30 or
            set(targets).intersection(meta["training"]+meta["refs"]+[v["char"] for v in old])):
        raise ValueError("Expected 30 disjoint targets")
    rng = random.Random(seed)
    rows = []
    for c in targets:
        order = ["single0","mean","tuned"]
        rng.shuffle(order)
        raw = Image.open(samples/(c+".png")).convert("L")
        rows.append(dict(char=c, options=candidates(run,c,order),
                         original=image_data(raw if white_ink else ImageOps.invert(raw))))
    payload = dict(prior=old, rows=rows, features=FEATURES, ref=meta["refs"][0])
    encoded = json.dumps(payload, separators=(",",":"))
    payload["id"] = hashlib.sha256(encoded.encode()).hexdigest()[:20]
    return payload


def main():
    p = argparse.ArgumentParser()
    for name in ("run","samples","prior","output"):
        p.add_argument(name, type=Path)
    p.add_argument("--choices", required=True)
    p.add_argument("--white-ink", action="store_true")
    p.add_argument("--seed", type=int, default=22)
    args = p.parse_args()
    data = build(args.run,args.samples,args.prior,args.choices,args.white_ink,args.seed)
    root = Path(__file__).parent
    html = (root/"preference.html").read_text(encoding="utf-8")
    html = html.replace("/*RANKER*/", (root/"ranker.js").read_text(encoding="utf-8"))
    html = html.replace("/*BALLOT*/", json.dumps(data).replace("<", r"\u003c"))
    args.output.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
