"""OH-024: reference-free (no manuscript target) glyph triage and bounded retries."""
import json
import numpy as np
from PIL import Image
from scipy.ndimage import label, distance_transform_edt, maximum_filter


def mask(image):
    ink = 1-np.asarray(image.convert("L"), dtype=float)/255
    ink = ink[3:-3,3:-3]
    labels, _ = label(ink>.30, np.ones((3,3)))
    keep = np.bincount(labels.ravel()) >= 7
    keep[0] = False
    ink = ink*keep[labels]
    y,x = np.nonzero(ink)
    if not len(x):
        return np.zeros((96,96)), 0
    crop = ink[y.min():y.max()+1,x.min():x.max()+1]
    longest = max(crop.shape)
    size = tuple(max(1,round(84*v/longest)) for v in reversed(crop.shape))
    tile = Image.new("L",(96,96))
    tile.paste(Image.fromarray(np.uint8(crop*255)).resize(size,Image.Resampling.BILINEAR),
               ((96-size[0])//2,(96-size[1])//2))
    return np.asarray(tile,dtype=float)/255, longest


def blobs(m):
    ids,_ = label(m, np.ones((3,3)))
    return int(np.count_nonzero(np.bincount(ids.ravel())[1:]>=10))


def inspect(image, template):
    ink,extent = mask(image)
    ref,_ = mask(template)
    m = ink>.25
    r = ref>.25
    if r.sum()==0:
        raise ValueError("No template ink")
    strength = float(maximum_filter(ink,3)[m].mean()) if m.any() else 0.
    coverage = float((distance_transform_edt(~m)[r]<=8).mean()) if m.any() else 0.
    outside = float((distance_transform_edt(~r)[m]>9).mean()) if m.any() else 1.
    density = float(ink.sum()/ref.sum())
    components, expected = blobs(m), blobs(r)
    flags = []
    if strength < .78:
        flags.append("faint")
    if extent < 38 or coverage < .60 or density < .20:
        flags.append("missing")
    if expected >= 3 and components*2 < expected and outside > .08:
        flags.append("possible_join")
    if outside>.25:
        flags.append("distortion")
    score = .45*coverage+.30*strength+.25*(1-outside)
    return dict(flags=flags, score=round(score,5), strength=round(strength,4),
                coverage=round(coverage,4), outside=round(outside,4), density=round(density,4),
                components=components, template_components=expected)


def run(chars, draw, template, out, steps, sweep=False):
    """Keep all candidates. Retry at the requested budget if no clean draw exists."""
    selected = out / "selected"
    selected.mkdir()
    report = {}
    for c in chars:
        ref = template(c)
        attempts = []
        images = []

        def attempt(n, offset):
            img = draw(c, n, offset)
            images.append(img)
            attempts.append(dict(path=f"s{n}-r{offset}/{c}.png", steps=n,
                                 seed=21+ord(c)+offset, **inspect(img, ref)))

        for n in ((8, 15, 20, 30) if sweep else (steps,)):
            attempt(n, 0)
        for offset in (1, 2):
            if any(not row["flags"] for row in attempts):
                break
            attempt(steps, offset)
        best = max(range(len(attempts)), key=lambda i: (
            not attempts[i]["flags"], attempts[i]["score"]))
        images[best].save(selected / (c+".png"))
        report[c] = dict(selected=attempts[best]["path"],
                         needs_review=bool(attempts[best]["flags"]), candidates=attempts)
        (out / "quality.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
    return report
