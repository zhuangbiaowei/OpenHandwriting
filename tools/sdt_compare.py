"""Compare four nested SDT runs against withheld white-on-black or black-on-white samples."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps


def normalized(mask):
    box = mask.point(lambda x: 255 if x >= 128 else 0).getbbox()
    if not box:
        raise ValueError("No ink")
    mask = mask.crop(box)
    scale = 96/max(mask.size)
    mask = mask.resize(tuple(max(1, round(v*scale)) for v in mask.size), Image.Resampling.LANCZOS)
    dest = Image.new("L", (112, 112))
    dest.paste(mask, ((112-mask.width)//2, (112-mask.height)//2))
    return dest


def overlap(a, b):
    x, y = [np.asarray(normalized(m).filter(ImageFilter.GaussianBlur(3)), dtype=float)
            for m in (a, b)]
    return float(np.sum(x*y)/np.sqrt(np.sum(x*x)*np.sum(y*y)))


def compare(root, samples, white_ink):
    previous, target = "", None
    scores = {}
    for count in (5, 15, 30, 60):
        path = root / str(count)
        info = json.loads((path / "report.json").read_text(encoding="utf-8"))
        text, refs = info["text"], info["references"]
        if target is None:
            target = text
        if (text != target or len(set(refs)) != count or len(refs) != count
                or not refs.startswith(previous) or set(refs).intersection(text)):
            raise ValueError("Inconsistent targets, reference leakage or non-nested samples")
        previous = refs
        image = Image.open(path / "OH-019.png").convert("L")
        row = {}
        for i, c in enumerate(text):
            original = samples / (c + ".png")
            if not original.is_file():
                continue
            mask = Image.open(original).convert("L")
            x, y = i%8*160, i//8*160
            tile = image.crop((x, y, x+160, y+160))
            row[c] = overlap(mask if white_ink else ImageOps.invert(mask), ImageOps.invert(tile))
        if not row:
            raise ValueError("No matching originals")
        scores[count] = dict(mean=float(np.mean(list(row.values()))), per_character=row)
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("--white-ink", action="store_true")
    args = parser.parse_args()
    print(json.dumps(compare(args.root, args.samples, args.white_ink), ensure_ascii=False, indent=2))
