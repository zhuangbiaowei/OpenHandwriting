"""OH-020: evaluate alternative pen lifts on the same SDT coordinates."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from scipy.ndimage import label

from sdt_compare import normalized, overlap


def length(seq):
    ends = np.flatnonzero(seq[:, 4])
    if not ends.size or ends[0] < 2 or not np.isfinite(seq).all():
        raise ValueError("Invalid or incomplete trajectory")
    return int(ends[0])


def metrics(seq):
    n = length(seq)
    lifts = int(seq[:n-1, 3].sum())
    return dict(lifts=lifts, connected_fraction=1-lifts/(n-1))


def components(mask):
    pixels = np.asarray(normalized(mask)) >= 128
    ids, _ = label(pixels, np.ones((3, 3)))
    return int((np.bincount(ids.ravel())[1:] >= 6).sum())


def render(seq):
    n = length(seq)
    xy = np.vstack(([0., 0.], seq[:n, :2])).cumsum(axis=0)
    xy -= xy.min(axis=0)
    if xy.max() <= 0:
        raise ValueError("Empty trajectory")
    xy = np.round(6 + xy * (132/xy.max()))
    tile = Image.new("L", (144, 144), 255)
    draw = ImageDraw.Draw(tile)
    for stroke in np.split(xy, np.flatnonzero(seq[:n-1, 3]) + 2):
        if len(stroke) > 1:
            draw.line(stroke.ravel().tolist(), fill=0, width=4)
    return tile


def relabel(seq, logits, bias):
    result = seq.copy()
    n = length(seq)
    if bias == 0:
        return result
    gap = logits[:n-1, 0] - logits[:n-1, 1]
    # Suppress adjacent breaks and preserve original pen lifts.
    for i in np.argsort(gap):
        if gap[i] >= bias:
            break
        if i >= n-2 or result[max(0, i-1):i+2, 3].any():
            continue
        result[i, 2:5] = [0, 1, 0]
    return result


def analyze(folder, samples=None, white_ink=False, bias=0):
    text = json.loads((folder/"report.json").read_text(encoding="utf-8"))["text"]
    coords = np.load(folder/"trajectory.npy")
    if bias and json.loads((folder/"report.json").read_text(encoding="utf-8")).get("lift_bias", 0):
        raise ValueError("Use unbiased input for post-processing")
    scores = np.load(folder/"pen.npy") if bias else None
    if coords.shape != (len(text), 120, 5) or (bias and scores.shape != (len(text), 120, 3)):
        raise ValueError("Unexpected trajectory or logit dimensions")
    result = []
    sheet = Image.new("L", (min(8, len(text))*160, ((len(text)+7)//8)*160), 255)
    for i, (c, seq) in enumerate(zip(text, coords)):
        if bias:
            seq = relabel(seq, scores[i], bias)
        tile = render(seq)
        sheet.paste(tile, (i%8*160+8, i//8*160+8))
        mask = ImageOps.invert(tile)
        entry = dict(char=c, components=components(mask), **metrics(seq))
        if samples and (samples/(c+".png")).is_file():
            original = Image.open(samples/(c+".png")).convert("L")
            if not white_ink:
                original = ImageOps.invert(original)
            entry.update(original_components=components(original), overlap=overlap(mask, original))
        result.append(entry)
    return result, sheet


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=Path)
    parser.add_argument("--white-ink", action="store_true")
    parser.add_argument("--post-bias", type=float, default=0)
    args = parser.parse_args()
    if not 0 <= args.post_bias <= 6:
        parser.error("Expected bias in [0,6]")
    report, image = analyze(args.folder, args.samples, args.white_ink, args.post_bias)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/"metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    image.save(args.output/"preview.png")
