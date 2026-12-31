"""OH-018: reproduce a Chinese SDT inference with official test references."""
import argparse
import hashlib
import json
import pickle
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

REV = "ba1da572c5c9947a192672e7de639987b878603f"
HASHES = {
    "checkpoint.pth": "e23ae03af8099c9fa09bc4f1b80dad3f3457cc73e651e4f6e23ff6aa1e41aa89",
    "C045-f.pkl": "2c6c40865325d0bfb393d386792eff6eb37949871f2067bba7b63225144a54bf",
    "Chinese_content.pkl": "374779cb759382e3c440c7d689ad280799c72b5d3ca9c63a7cb9b8efaa865047",
}


def verify(root):
    for name, expected in HASHES.items():
        with (root / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"File mismatch: {name}")


def prepare(src, dest):
    # Read the pinned git objects, leaving the user's checkout untouched.
    for name in ("models/model", "models/encoder", "models/gmm",
                 "models/transformer", "utils/util"):
        path = name + ".py"
        raw = subprocess.check_output(["git", "-C", src, "show", REV + ":" + path])
        code = raw.decode().replace("pretrained=True", "weights=None")
        code = code.replace("torch.Tensor([500.0]).cuda()", "z.new_tensor([500.0])")
        code = code.replace("dtype=torch.int64).cuda()", "dtype=torch.int64, device=pi.device)")
        target = dest / path
        target.parent.mkdir(exist_ok=True)
        (target.parent / "__init__.py").touch()
        target.write_text(code, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--text", default="春风吹绿江南雨夜听松雪落满城星辰")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=Path)
    parser.add_argument("--count", type=int, default=15)
    parser.add_argument("--seed", type=int, default=19)
    parser.add_argument("--white-ink", action="store_true")
    parser.add_argument("--record-pen", action="store_true", help="Save raw pen state scores")
    parser.add_argument("--lift-bias", type=float, default=0.0)
    args = parser.parse_args()
    if not 0 <= args.lift_bias <= 6:
        parser.error("Expected a lift bias between 0 and 6")
    root, text = args.root, args.text
    verify(root)
    content = pickle.loads((root / "Chinese_content.pkl").read_bytes())
    if not 1 <= len(text) <= 64 or set(text) - content.keys():
        parser.error("Expected 1–64 characters from the Chinese SDT dictionary")
    if args.samples:
        from sdt_refs import references
        refs = references(args.samples, text, args.count, args.seed, args.white_ink)
    else:
        refs = [v for v in pickle.loads((root / "C045-f.pkl").read_bytes())
                if v["label"] not in text][:15]
    torch.set_num_threads(1 if args.samples else 4)
    torch.manual_seed(18)
    with tempfile.TemporaryDirectory() as tmp:
        prepare(root / "SDT", Path(tmp))
        sys.path.insert(0, tmp)
        from models.model import SDT_Generator
        from utils.util import coords_render
        model = SDT_Generator()
        model.load_state_dict(torch.load(root / "checkpoint.pth", map_location="cpu",
                                         weights_only=True), strict=True)
        model.eval().to(args.device)
        style = torch.tensor(np.stack([v["img"] for v in refs]), dtype=torch.float32)
        style = style.reshape(1, len(refs), 1, 64, 64).to(args.device) / 255
        batch_size = 8 if args.samples else 4
        logits, steps = [], []
        if args.record_pen:
            model.EmbtoSeq.register_forward_hook(
                lambda module, inputs, output: steps.append(output[:, :3].detach().clone()))
        if args.lift_bias:
            def adjust_lift(module, inputs, output):
                # Keep the original end-of-sequence decision.
                adjusted = output.clone()
                active = output[:, :3].argmax(-1) != 2
                adjusted[active, 1] += args.lift_bias
                return adjusted
            model.EmbtoSeq.register_forward_hook(adjust_lift)
        start = time.monotonic()
        result = []
        with torch.inference_mode():
            for i in range(0, len(text), batch_size):
                batch = np.stack([content[c] for c in text[i:i+batch_size]])
                x = torch.tensor(batch, dtype=torch.float32, device=args.device)[:, None] / 255
                y = model.inference(style.repeat(len(x), 1, 1, 1, 1), x, 120)
                result.extend(y.cpu().numpy())
                if args.record_pen:
                    scores = torch.stack(steps, dim=1).cpu().numpy()
                    logits.extend(np.pad(scores, ((0, 0), (0, 120-scores.shape[1]), (0, 0))))
                    steps.clear()
        elapsed = time.monotonic() - start
        sheet = Image.new("L", (min(8, len(text))*160, ((len(text)+7)//8)*160), 255)
        lengths = []
        for i, seq in enumerate(result):
            end = np.flatnonzero(seq[:, 4])
            if not len(end) or not np.isfinite(seq).all():
                raise ValueError(f"Incomplete trajectory: {text[i]}")
            lengths.append(int(end[0]))
            traj = np.vstack(([0, 0, 1, 0, 0], seq))
            tile = coords_render(traj, True, 144, 144, 4, board=6)
            if tile.getextrema() != (0, 255):
                raise ValueError(f"Invalid rendering: {text[i]}")
            sheet.paste(tile, (i%8*160+8, i//8*160+8))
        args.out.mkdir(parents=True, exist_ok=False)
        sheet.save(args.out / ("OH-019.png" if args.samples else "OH-018.png"))
        np.save(args.out / "trajectory.npy", np.stack(result))
        if args.record_pen:
            np.save(args.out / "pen.npy", np.stack(logits))
        report = dict(text=text, lift_bias=args.lift_bias, count=len(refs), seed=args.seed if args.samples else None, revision=REV, device=args.device, torch=str(torch.__version__),
                      references="".join(v["label"] for v in refs), seconds=elapsed,
                      steps=lengths, vocabulary=len(content), parameters=sum(p.numel() for p in model.parameters()))
        info = json.dumps(report, ensure_ascii=False, indent=2)
        (args.out / "report.json").write_text(info, encoding="utf-8")
        print(info)


if __name__ == "__main__":
    main()
