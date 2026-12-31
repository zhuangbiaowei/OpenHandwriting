"""OH-020 optional standalone FontDiffuser comparison. Run in its own environment."""
import argparse
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
import torch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("style", type=Path)
    parser.add_argument("text")
    parser.add_argument("output", type=Path)
    parser.add_argument("--white-ink", action="store_true")
    parser.add_argument("--font", default="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    args = parser.parse_args()
    if not 1 <= len(args.text) <= 32 or args.style.stem in args.text:
        parser.error("Use 1–32 targets different from the reference")
    torch.set_num_threads(2)
    sys.path.insert(0, str(args.repo.resolve()))
    import sample
    sys.argv = ["sample.py", "--demo", "--device", "cpu", "--ckpt_dir", str(args.repo/"ckpt"),
                "--algorithm_type", "dpmsolver++", "--guidance_type", "classifier-free",
                "--guidance_scale", "7.5", "--num_inference_steps", "20", "--method", "multistep"]
    opt = sample.arg_parse()
    torch.manual_seed(20)
    pipe = sample.load_fontdiffuer_pipeline(opt)
    pipe.model.eval()
    font = ImageFont.truetype(args.font, 80, index=2)
    mask = Image.open(args.style).convert("L")
    if not args.white_ink:
        mask = ImageOps.invert(mask)
    mask = ImageOps.contain(mask, (84, 84))
    style = Image.new("RGB", (96, 96), "white")
    style.paste(ImageOps.invert(mask), ((96-mask.width)//2, (96-mask.height)//2))
    args.output.mkdir(parents=True, exist_ok=False)
    for c in args.text:
        if not "一" <= c <= "鿿":
            parser.error("Only basic Chinese characters are supported")
        content = Image.new("RGB", (96, 96), "white")
        ImageDraw.Draw(content).text((48, 48), c, fill="black", font=font, anchor="mm")
        image = sample.sampling(opt, pipe, content, style)
        image.save(args.output / (c + ".png"))


if __name__ == "__main__":
    main()
