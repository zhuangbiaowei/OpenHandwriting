"""Typeset generated glyphs without changing their stroke geometry."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


def page(folder, lines, overrides=None):
    overrides = overrides or {}
    rows = lines.split("/")
    if not all(rows) or len(rows) > 30 or max(map(len, rows)) > 50:
        raise ValueError("Expected 1–30 rows of 1–50 characters")
    width = 128 + 107*max(map(len, rows))
    paper = Image.new("RGB", (width, 116+144*len(rows)), "#fcfbf6")
    draw = ImageDraw.Draw(paper)
    for i,line in enumerate(rows):
        y = 54+144*i
        x = 68
        draw.line((55, y+109, width-55, y+109), "#cddbd8")
        for c in line:
            if c in "，。":
                if c == "。":
                    draw.ellipse((x+2,y+80,x+13,y+91), outline="#172835", width=3)
                else:
                    draw.line([(x+9,y+78),(x+8,y+85),(x+2,y+93)], fill="#172835", width=4)
                x += 44
                continue
            if not "一" <= c <= "鿿":
                raise ValueError("Only Chinese characters and ，。 supported")
            mask = ImageOps.invert(Image.open(overrides.get(c, folder/(c+".png"))).convert("L"))
            mask = mask.crop((3,3,93,93)).resize((104,104), Image.Resampling.LANCZOS)
            paper.paste("#172835", (x,y,x+104,y+104), mask)
            x += 107
    return paper


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("lines", help="Use / for line breaks")
    parser.add_argument("output", type=Path)
    parser.add_argument("--replace", action="append", type=Path, default=[],
                        help="Use a manually chosen 字.png for every occurrence of 字")
    args = parser.parse_args()
    overrides = {p.stem: p for p in args.replace}
    if len(overrides) != len(args.replace) or any(
            len(c) != 1 or c not in args.lines or not "一" <= c <= "鿿" for c in overrides):
        parser.error("Expected one file per replacement, named for a character in the text")
    page(args.folder, args.lines, overrides).save(args.output)
