"""Generate a five-language printed smoke corpus, independent of user data."""
import argparse
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from PIL import Image, ImageDraw, ImageFont

from backend.annotations import scripts
from backend.datasets import dump
from tools.benchmark import write


def demo(dest, fonts):
    languages={
        "zh-CN":("山","水","林"),
        "en":("open","book","pen"),
        "ja":("あ","空","雲"),
        "ko":("달","별","빛"),
        "ar":("باب","بيت","قلم")}
    dest.mkdir(mode=0o700)
    cases,rows=[],[]
    with ZipFile(dest/"reference.zip","x") as z:
        for lang,(a,b,missing) in languages.items():
            font=ImageFont.truetype(str(fonts/{"en":"truetype/noto/NotoSans-Regular.ttf",
                "ar":"truetype/noto/NotoSansArabic-Regular.ttf"}.get(lang,"opentype/noto/NotoSansCJK-Regular.ttc")),
                48,index={"zh-CN":2,"ko":1}.get(lang,0))
            profile=dict(language=lang,writer_id="demo-"+lang,style="synthetic-print")
            for i,token in enumerate((a,b,a)):
                sid=f"demo-{lang}-{i}"
                image=Image.new("L",(300,160),255)
                ImageDraw.Draw(image).text((150,80),token,anchor="mm",fill=0,font=font,
                    stroke_width=int(i==2),direction="rtl" if lang=="ar" else "ltr")
                buf=BytesIO()
                image.save(buf,"PNG")
                z.writestr(ZipInfo(sid+".png"),buf.getvalue())
                rows.append(dict(profile,version="0.1.0",sample_id=sid,page_id=sid,granularity="page",
                    region_px=[0,0,*image.size],text=token,scripts=scripts(token),image=sid+".png",
                    source="scan",reviewed=True,split="reference",consent_ref="synthetic-only"))
            sep=" " if lang in ("en","ar") else ""
            cases.append(dict(profile,id=lang+"-seen",text=sep.join([a,b,a])))
            cases.append(dict(profile,id=lang+"-gap",text=sep.join([b,missing])))
        z.writestr(ZipInfo("manifest.jsonl"),"".join(dump(r)+"\n" for r in rows).encode())
    write(dest/"cases.json",cases)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--fonts",type=Path,default=Path("/usr/share/fonts"))
    args=parser.parse_args()
    demo(args.dest,args.fonts)
