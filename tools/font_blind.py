"""Generate a standalone blind ballot and separate per-glyph metrics."""
import argparse
import base64
import io
import json
import random
from pathlib import Path
from PIL import Image, ImageOps
from sdt_compare import normalized, overlap


def inline(mask):
    data = io.BytesIO()
    ImageOps.invert(normalized(mask)).save(data, "PNG")
    return '<img alt="字形" src="data:image/png;base64,' + base64.b64encode(data.getvalue()).decode() + '">'


def build(folder, samples, white_ink, seed, margin=0):
    meta = json.loads((folder/"run.json").read_text(encoding="utf-8"))
    names = dict(single0="单字 · "+meta["refs"][0], single1="单字 · "+meta["refs"][1],
                 mean="八字融合", tuned="融合＋微调")
    rng = random.Random(seed)
    rows, key, scores = [], [], {}
    for i,c in enumerate(meta["held"]):
        raw = Image.open(samples/(c+".png")).convert("L")
        original = raw if white_ink else ImageOps.invert(raw)
        cells = ['<div>原稿'+inline(original)+'</div>']
        order = list(names)
        rng.shuffle(order)
        key.append([names[k] for k in order])
        scores[c] = {}
        for j,k in enumerate(order):
            mask = ImageOps.invert(Image.open(folder/k/(c+".png")).convert("L"))
            if margin:
                mask = ImageOps.crop(mask, margin)
            scores[c][k] = overlap(original, mask)
            cells.append(f'<button data-row="{i}" data-col="{j}">{"ABCD"[j]}'+inline(mask)+'</button>')
        rows.append('<section>'+''.join(cells)+'</section>')
    html = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenHandwriting · 盲选</title><style>
body{margin:3% auto;padding:0 2%;max-width:900px;font:16px system-ui;color:#163e43}
section{display:grid;grid-template-columns:repeat(5,1fr);gap:1%;margin:12px 0}
section>*{background:white;border:1px solid #ccdcd9;border-radius:9px;padding:6px;text-align:center}
button{font:inherit;color:inherit;cursor:pointer}img{display:block;width:100%;max-width:112px;margin:6px auto}
section div{background:#ebf4f3}button.selected{outline:3px solid #147965}
#reveal{background:#16564e;color:white;border:none;border-radius:8px;padding:12px 18px}
#reveal:disabled{opacity:.45}p{line-height:1.6}</style>
<h1>哪一个最像你的字？</h1>
<p>每行左侧是原稿。每行候选顺序都重新打乱，请各选一个。揭晓前可改选。页面离线运行，关闭后不保留选择。</p>
""" + "".join(rows) + """
<button id="reveal" disabled>揭晓各组方法</button><p id="result"></p><script>
const key=KEYDATA, votes={}, reveal=document.querySelector('#reveal');
const buttons=[...document.querySelectorAll('section button')];
buttons.forEach(b=>b.onclick=()=>{
 const {row,col}=b.dataset;
 b.parentElement.querySelectorAll('button').forEach(x=>x.classList.toggle('selected',x===b));
 votes[row]=key[row][col];reveal.disabled=Object.keys(votes).length!==key.length;
});
reveal.onclick=()=>{
 const count={};
 for(const method of Object.values(votes)) count[method]=(count[method]||0)+1;
 buttons.forEach(b=>{b.firstChild.textContent=key[b.dataset.row][b.dataset.col];b.disabled=true});
 document.querySelector('#result').textContent=Object.entries(count).map(([n,k])=>n+' '+k+' 票').join(' ｜ ');
 reveal.disabled=true;
};
</script></html>""".replace("KEYDATA", json.dumps(key))
    return html, scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("--white-ink", action="store_true")
    parser.add_argument("--seed", type=int, default=21)
    parser.add_argument("--margin", type=int, choices=range(4), default=0)
    args = parser.parse_args()
    html, scores = build(args.folder, args.samples, args.white_ink, args.seed, args.margin)
    (args.folder/"OH-021.html").write_text(html, encoding="utf-8")
    (args.folder/"scores.json").write_text(json.dumps(scores, ensure_ascii=False, indent=2), encoding="utf-8")
