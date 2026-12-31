"""Offline paired first-draw evaluation against the OH-023 dynamic baseline."""
import argparse
import base64
import io
import hashlib
import json
import random
from pathlib import Path
from statistics import mean

from PIL import Image, ImageOps
from structure_compare import read, overlap, image_data


def candidate(mask):
    if mask.getextrema()[1] >= 128:
        return image_data(mask)
    stream = io.BytesIO()
    ImageOps.invert(mask).resize((112, 112)).save(stream, "PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


def compare(split, baseline, run, samples, white_ink):
    meta = read(split)
    fit = read(run/"fit.json")
    refs = read(run/"selection.json")
    previous = read(baseline/"selection.json")
    pool = set(meta["training"] + meta["refs"])
    if (not refs or not set(refs) <= set(meta["held"]) or set(refs) & pool
            or not set(fit["training"]) <= pool):
        raise ValueError("Invalid holdout")
    sides = [i % 2 for i in range(len(refs))]
    random.Random(25).shuffle(sides)
    cards, metrics = [], []
    for (c, rows), side in zip(refs.items(), sides):
        labels = "".join(r["char"] for r in rows)
        if (rows != previous[c] or len(set(labels)) != 8 or not set(labels) <= pool):
            raise ValueError("Mismatched references")
        file = c + ".png"
        original = Image.open(samples/file).convert("L")
        if not white_ink:
            original = ImageOps.invert(original)
        paths = (baseline/"dynamic", run/f"s{meta['steps']}-r0")
        masks = [ImageOps.crop(ImageOps.invert(Image.open(p/file).convert("L")), 3)
                 for p in paths]
        scores = [overlap(original, m) if m.getextrema()[1] >= 128 else 0 for m in masks]
        metrics.append(dict(char=c, base=scores[0], tuned=scores[1]))
        options = list(map(candidate, masks))
        cards.append(dict(char=c, orig=image_data(original), dynamic=side, refs=labels,
                          matched=any(r["same_slot"] for r in rows),
                          options=options if side else options[::-1]))
    return cards, dict(base=mean(r["base"] for r in metrics),
                       tuned=mean(r["tuned"] for r in metrics), rows=metrics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("split", "baseline", "run", "samples"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--white-ink", action="store_true")
    args = parser.parse_args()
    cards, report = compare(**vars(args))
    identity = hashlib.sha256(json.dumps(cards).encode()).hexdigest()[:20]
    data = json.dumps(dict(study="OH-025", cards=cards, id=identity))
    html = Path(__file__).with_name("structure.html").read_text(encoding="utf-8")
    (args.run/"OH-025.html").write_text(html.replace("/*PAYLOAD*/", data), encoding="utf-8")
    (args.run/"metrics.json").write_text(json.dumps(report, ensure_ascii=False,
                                                  indent=2), encoding="utf-8")
