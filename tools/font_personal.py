"""OH-021. CPU FontDiffuser adapter experiment, opaque grayscale samples."""
import argparse
import json
import random
import sys
from pathlib import Path

import torch
from PIL import Image, ImageOps, ImageFont, ImageDraw


def split(chars, held, novel, seed):
    if set(novel) & set(chars) or not set(held) <= set(chars):
        raise ValueError("Invalid holdout or novel labels")
    train = sorted(set(chars) - set(held))
    random.Random(seed).shuffle(train)
    if len(train) < 24:
        raise ValueError("Need at least 24 training labels")
    return train


def main():
    p = argparse.ArgumentParser()
    p.add_argument("repo", type=Path)
    p.add_argument("samples", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--white-ink", action="store_true")
    p.add_argument("--held", default="木花书公")
    p.add_argument("--novel", default="春风拂柳燕子归巢暮雨初歇月映江南")
    p.add_argument("--steps", type=int, default=10)
    p.add_argument("--font", default="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    p.add_argument("--adapter", type=Path, help="Reuse weights instead of training")
    p.add_argument("--study", type=Path, help="OH-021 run.json for a new disjoint preference study")
    p.add_argument("--structure", type=Path, help="OH-022 run.json")
    p.add_argument("--ids", type=Path, help="CJKVI ids.txt")
    p.add_argument("--targets", help="Additional unseen characters instead of the held-out study")
    p.add_argument("--quality", help="Probe held-out or new targets with structural references")
    p.add_argument("--sweep", action="store_true", help="Compare 8/15/20/30 steps")
    tune = p.add_mutually_exclusive_group()
    tune.add_argument("--finetune", type=int, metavar="N")
    tune.add_argument("--head", type=Path, help="Replay OH-025 output layers")
    a = p.parse_args()
    if (a.finetune is not None or a.head) and not a.quality:
        p.error("OH-025 requires --quality and --structure")
    if a.quality and (not a.structure or a.targets):
        p.error("Use --quality with --structure and without --targets")
    if a.sweep and not a.quality:
        p.error("--sweep requires --quality")
    if a.targets and not a.structure:
        p.error("--targets requires --structure")
    if a.structure:
        if not a.ids or a.adapter or a.study:
            p.error("Structure mode requires --ids and an unmodified base model")
        prev = json.loads(a.structure.read_text(encoding="utf-8"))
        a.held = a.quality or a.targets or prev["held"]
        a.novel = ""
        if not a.quality:
            a.steps = prev["steps"]
    if a.study and a.adapter:
        p.error("Choose study or adapter replay")
    if not 5 <= a.steps <= 100 or (not a.novel and not a.study and not a.structure) or (not a.adapter and not a.held):
        p.error("Expected 5–100 steps and nonempty targets")
    chars = [f.stem for f in a.samples.glob("*.png") if len(f.stem)==1 and "一"<=f.stem<="鿿"]
    if not all("一"<=c<="鿿" for c in a.held+a.novel):
        p.error("Only Chinese glyphs accepted")
    if a.targets and set(chars).intersection(a.targets):
        p.error("Targets must be unseen")
    if not a.adapter and not a.structure:
        train = split(chars, a.held, a.novel, 19)
    if a.study:
        prior = json.loads(a.study.read_text(encoding="utf-8"))
        refs = prior["refs"]
        prior_seen = set(refs + prior["training"] + list(prior["held"]))
        if (len(set(a.held)) != 30 or len(a.held) != 30 or prior_seen.intersection(a.held)
                or len(refs) != 8 or len(set(refs)) != 8 or not set(refs) <= set(train)):
            p.error("Expected 30 fresh targets and 8 distinct existing references")
        train = refs + [c for c in train if c not in refs]
    torch.set_num_threads(2)
    torch.manual_seed(21)
    sys.path.insert(0, str(a.repo.resolve()))
    import sample
    sys.argv = ["sample.py", "--demo", "--device", "cpu", "--ckpt_dir", str(a.repo/"ckpt"),
                "--algorithm_type", "dpmsolver++", "--guidance_type", "classifier-free",
                "--guidance_scale", "7.5", "--num_inference_steps", str(a.steps), "--method", "multistep"]
    opt = sample.arg_parse()
    pipe = sample.load_fontdiffuer_pipeline(opt)
    model = pipe.model.eval().requires_grad_(False)
    if a.study or a.structure:
        model.unet.to(memory_format=torch.channels_last)
    schedule = sample.build_ddpm_scheduler(args=opt)
    font = ImageFont.truetype(a.font, 80, index=2)
    a.out.mkdir(parents=True, exist_ok=False)

    def template(c):
        content = Image.new("RGB", (96, 96), "white")
        ImageDraw.Draw(content).text((48, 48), c, fill="black", font=font, anchor="mm")
        return content

    def pair(c):
        content = template(c)
        mask = Image.open(a.samples/(c+".png")).convert("L")
        if not a.white_ink:
            mask = ImageOps.invert(mask)
        mask = ImageOps.contain(mask, (84, 84))
        ink = Image.new("RGB", (96, 96), "white")
        ink.paste(ImageOps.invert(mask), ((96-mask.width)//2, (96-mask.height)//2))
        return sample.image_process(opt, content, ink)[:2]

    def encode(x):
        last, residual = model.content_encoder(x)
        return list(residual)+[last]

    def style(labels):
        images = torch.cat([pair(c)[1] for c in labels])
        embedding = model.style_encoder(images)[0].mean(0, keepdim=True)
        return embedding, [v.mean(0, keepdim=True) for v in encode(images)]

    def predict(x, t, features, content, residual):
        states = [features, list(content), features.flatten(2).transpose(1, 2), list(residual)]
        return model.unet(x, t, encoder_hidden_states=states,
                          content_encoder_downsample_size=opt.content_encoder_downsample_size)[0]

    blank = torch.ones(1, 3, 96, 96)
    blank_style = model.style_encoder(blank)[0]
    blank_content = encode(blank)
    if a.structure:
        from structure import load_ids, selector
        pool = prev["refs"] + prev["training"]
        if set(pool) & set(a.held) or not set(pool) <= set(chars):
            p.error("Reference leakage or missing samples")
        if a.finetune is not None and not 1 <= a.finetune <= len(prev["training"]):
            p.error("Invalid training count")
        choose = selector(pool, load_ids(a.ids), template)
        selection = {c: choose(c) for c in a.held}
        (a.out/"selection.json").write_text(json.dumps(selection, ensure_ascii=False, indent=2), encoding="utf-8")
    elif a.adapter:
        data = torch.load(a.adapter, map_location="cpu", weights_only=True)
        tuned = data["fused"]*(1+data["gain"])+data["shift"]
        residual = data["residual"]
    else:
        refs = train[:8]
        fused, residual = style(refs)
        print("refs", refs, fused.shape, flush=True)
        # Learn a channel-wise gain and shift on the mean style feature.
        gain = torch.nn.Parameter(torch.zeros_like(fused[:, :, :1, :1]))
        shift = torch.nn.Parameter(torch.zeros_like(gain))
        optimizer = torch.optim.Adam([gain, shift], lr=.003 if a.study else .015)
        losses = []
        fitting = train[8:] if a.study else train[8:24]
        for i, c in enumerate(fitting):
            src, target = pair(c)
            t = torch.tensor([[250, 500, 700, 400][i%4]])
            noise = torch.randn_like(target)
            noisy = schedule.add_noise(target, noise, t)
            optimizer.zero_grad()
            pred = predict(noisy, t, fused*(1+gain)+shift, encode(src), residual)
            loss = (noise-pred).square().mean()
            if not torch.isfinite(loss):
                raise ValueError("Non-finite training loss")
            loss.backward()
            optimizer.step()
            losses.append(loss.item())
            print(i, losses[-1], flush=True)
        tuned = (fused*(1+gain)+shift).detach()
        torch.save(dict(gain=gain.detach(), shift=shift.detach(), fused=fused, residual=residual),
                   a.out/"adapter.pt")
        meta = dict(refs=refs, training=fitting, held=a.held, novel=a.novel,
                    losses=losses, steps=a.steps, parameters=gain.numel()+shift.numel())
        (a.out/"run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))

    @torch.no_grad()
    def generate(name, labels, embedding, res, steps=None, offset=0):
        folder = a.out/name
        folder.mkdir(exist_ok=True)
        features = torch.cat([blank_style, embedding])
        style_res = [torch.cat([b, r]) for b,r in zip(blank_content,res,strict=True)]
        for c in labels:
            src = sample.image_process(opt, template(c), Image.new("RGB", (96, 96), "white"))[0]
            contents = encode(torch.cat([blank,src]))
            def cached(x, t, cond, **kwargs):
                return predict(x, t, features, contents, style_res)
            model.forward = cached
            img = pipe.generate(content_images=src, style_images=blank, batch_size=1, order=opt.order,
                num_inference_step=steps or a.steps, content_encoder_downsample_size=opt.content_encoder_downsample_size,
                algorithm_type=opt.algorithm_type, skip_type=opt.skip_type, method=opt.method,
                correcting_x0_fn=opt.correcting_x0_fn, generator=torch.Generator().manual_seed(21+ord(c)+offset))[0]
            img.save(folder/(c+".png"))
            print(name,c,flush=True)
        return img

    if a.quality:
        from quality import run
        if a.finetune:
            from finetune import fit
            weights, info = fit(model.unet, prev["training"][:a.finetune], choose,
                                pair, encode, style, predict, schedule)
            torch.save(weights, a.out/"head.pt")
            (a.out/"fit.json").write_text(json.dumps(info, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
        elif a.head:
            from finetune import restore
            restore(model.unet, a.head)
        def draw(c, steps, offset):
            rows = selection[c]
            return generate(f"s{steps}-r{offset}", c, *style([r["char"] for r in rows]),
                            steps=steps, offset=offset)
        report = run(list(selection), draw, template, a.out, a.steps, a.sweep)
        flagged = "".join(c for c, row in report.items() if row["needs_review"])
        print("Unresolved warnings:", flagged or "none", "– visually check all selected glyphs.")
        return
    if a.structure:
        generate("control", a.held if a.targets else a.held[:1], *style(prev["refs"]))
        for c, rows in selection.items():
            generate("dynamic", c, *style([r["char"] for r in rows]))
        return
    if a.adapter:
        generate("tuned", a.novel, tuned, residual)
        return
    for i in range(1 if a.study else 2):
        generate("single"+str(i), a.held, *style([refs[i]]))
    generate("mean", a.held, fused, residual)
    generate("tuned", a.held+a.novel, tuned, residual)


if __name__ == "__main__":
    main()
