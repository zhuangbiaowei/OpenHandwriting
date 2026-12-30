"""Read-only local OCR and horizontal whitespace segmentation."""
import os
import subprocess
from io import BytesIO
from threading import BoundedSemaphore

from fastapi import HTTPException
from PIL import Image, ImageOps

LANGS = {"zh": "chi_sim", "zh-CN": "chi_sim", "en": "eng", "ja": "jpn", "ko": "kor", "ar": "ara"}
SLOTS = BoundedSemaphore(2)


def projection(raw, x, y):
    with Image.open(BytesIO(raw)) as image:
        gray = ImageOps.grayscale(image)
        w, h = gray.size
        gray.thumbnail((1600, 2400))
        a, b = gray.size
        mask = ImageOps.autocontrast(gray).point(lambda v: 255 if v < 175 else 0)
        bands = []
        for i in range(b):
            row = mask.crop((0,i,a,i+1))
            if row.histogram()[255] < max(2, a//500):
                continue
            if bands and i-bands[-1][1] <= max(2,b//300,6 if bands[-1][1]-bands[-1][0] <= 5 else 0):
                bands[-1][1] = i+1
            else:
                bands.append([i,i+1])
        lines = []
        for top,bottom in bands:
            if bottom-top < 2:
                continue
            l,_,r,_ = mask.crop((0,top,a,bottom)).getbbox()
            box = [x+max(0,l-2)*w//a, y+max(0,top-1)*h//b,
                   x+min(a,r+2)*w//a, y+min(b,bottom+1)*h//b]
            lines.append(dict(box=box,text="",confidence=None))
        return lines


def parse(tsv, lang, x, y, w, h):
    groups = {}
    for row in tsv.splitlines():
        fields = row.split("\t",11)
        if len(fields)!=12 or fields[0]!="5" or not fields[11].strip():
            continue
        l,t,width,height = map(int,fields[6:10])
        if not (0<=l<l+width<=w and 0<=t<t+height<=h):
            continue
        groups.setdefault(tuple(fields[1:5]),[]).append(
            (x+l,y+t,x+l+width,y+t+height,float(fields[10]),fields[11].strip()))
    lines = []
    for words in groups.values():
        left,top,right,bottom,scores,texts = zip(*words)
        sep = "" if lang in ("zh","zh-CN","ja") else " "
        text = sep.join(texts)
        if lang=="ko":
            # Tesseract can emit one syllable per token inside a larger overlapping box.
            text, edge = texts[0], right[0]
            for i in range(1,len(words)):
                text += ("" if left[i]<edge else " ") + texts[i]
                edge = max(edge,right[i])
        lines.append(dict(box=[min(left),min(top),max(right),max(bottom)],
                          confidence=round(sum(scores)/len(scores),1),text=text))
    return lines


def suggest(raw, lang, box, mode):
    x,y,r,b = box
    if mode=="layout":
        lines = projection(raw,x,y)
    else:
        code = LANGS[lang]
        try:
            result = subprocess.run(
                ["tesseract","stdin","stdout","-l",code,"--psm",
                 {"page":"6","line":"7","word":"8","character":"10"}[mode],
                 "-c","tessedit_create_tsv=1"],
                input=raw,capture_output=True,timeout=45,env={**os.environ,"OMP_THREAD_LIMIT":"1"})
        except subprocess.TimeoutExpired:
            raise HTTPException(504,"识别超时，请缩小选区后重试。")
        except OSError:
            raise HTTPException(503,"未找到可运行的 Tesseract，请安装后重试或使用空白分行。")
        if result.returncode:
            raise HTTPException(503,f"识别失败，请检查 Tesseract 和 {code} 语言包。")
        lines = parse(result.stdout.decode("utf8"),lang,x,y,r-x,b-y)
    text = "\n".join(line["text"] for line in lines).strip()
    if len(lines)>2000 or len(text)>20000:
        raise HTTPException(422,"候选过多，请缩小选区。")
    return dict(lines=lines,text=text)
