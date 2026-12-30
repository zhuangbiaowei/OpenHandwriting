"""Smoke test for the OH-012 printed fixture. Requires all five language packs."""
import argparse
from io import BytesIO
from pathlib import Path

from PIL import Image
from backend.datasets import unpack
from backend.ocr import suggest


def check(path):
    rows, assets, _ = unpack(path.read_bytes())
    passed = set()
    for row in rows:
        if row["granularity"] != "page" or row["split"] != "test":
            continue
        lang = row["language"]
        if row["style"] != "synthetic-print" or row["writer_id"] != "synthetic-"+lang:
            raise ValueError("Use only the OH-012 synthetic fixture")
        with Image.open(BytesIO(assets[row["image"]])) as image:
            # Remove only the printed fixture header.
            box = [0,50,*image.size]
            buf = BytesIO()
            image.crop(box).save(buf,"PNG")
        ocr = suggest(buf.getvalue(),lang,box,"page")
        layout = suggest(buf.getvalue(),lang,box,"layout")
        n, m = len(ocr["lines"]),len(layout["lines"])
        print(lang,"OCR lines",n,"layout lines",m,"exact text",ocr["text"]==row["text"])
        if n==m==len(row["text"].splitlines()) and ocr["text"]:
            passed.add(lang)
    return passed=={"zh","en","ja","ko","ar"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture",type=Path)
    raise SystemExit(0 if check(parser.parse_args().fixture) else 1)
