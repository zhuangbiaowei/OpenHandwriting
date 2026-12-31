"""Build deterministic, nested SDT style sets from individual Chinese PNGs."""
import random
from PIL import Image, ImageOps
import numpy as np


def references(folder, targets, count, seed, white_ink=False):
    paths = sorted(p for p in folder.glob("*.png")
                   if len(p.stem) == 1 and "一" <= p.stem <= "鿿" and p.stem not in targets)
    if not 1 <= count <= min(60, len(paths)):
        raise ValueError(f"Need 1–60 references; {len(paths)} eligible after exclusion")
    random.Random(seed).shuffle(paths)
    result = []
    for path in paths[:count]:
        with Image.open(path) as source:
            mask = source.convert("L")
        if not white_ink:
            mask = ImageOps.invert(mask)
        box = mask.point(lambda x: 255 if x >= 128 else 0).getbbox()
        if not box or mask.getextrema()[0] >= 128:
            raise ValueError(f"Empty or solid sample: {path.name}")
        mask = mask.crop(box)
        scale = 56 / max(mask.size)
        mask = mask.resize(tuple(max(1, round(d*scale)) for d in mask.size), Image.Resampling.LANCZOS)
        tile = Image.new("L", (64, 64), 255)
        tile.paste(ImageOps.invert(mask), ((64-mask.width)//2, (64-mask.height)//2))
        result.append(dict(label=path.stem, img=np.asarray(tile)))
    return result
