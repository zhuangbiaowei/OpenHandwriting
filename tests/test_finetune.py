import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


@unittest.skipUnless(importlib.util.find_spec("torch"), "optional torch")
class HeadTests(unittest.TestCase):
    def test_fit_and_replay(self):
        import torch
        from torch import nn
        from finetune import fit, restore
        model = nn.Sequential()
        model.add_module("body", nn.Linear(3, 3))
        model.add_module("conv_norm_out", nn.LayerNorm(3))
        model.add_module("conv_out", nn.Linear(3, 3))
        original = model.body.weight.detach().clone()
        x = torch.ones(1, 3)
        args = (lambda c: (x, x), lambda s: s, lambda refs: (None, None),
                lambda noisy, *args: model(noisy),
                SimpleNamespace(add_noise=lambda target, noise, t: target+noise))
        state, info = fit(model, ["甲"], lambda c: [{"char": "乙"}], *args)
        self.assertGreater(info["update_norm"], 0)
        self.assertTrue(torch.equal(model.body.weight, original))
        self.assertFalse(any(v.requires_grad for v in model.parameters()))
        expected = model(x)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"head.pt"
            torch.save(state, path)
            model.conv_out.weight.zero_()
            restore(model, path)
            self.assertTrue(torch.equal(model(x), expected))
        with self.assertRaises(ValueError):
            fit(model, ["甲"], lambda c: [{"char": c}], *args)


class ComparisonTests(unittest.TestCase):
    def test_split_and_side_balance(self):
        import json
        from PIL import Image
        from finetune_compare import compare

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            refs = "一二三四五六七八"
            held = "甲乙"
            split = dict(refs=list(refs), training=[], held=held, steps=8)
            (root/"split.json").write_text(json.dumps(split))
            selection = {c: [dict(char=r, same_slot=[]) for r in refs] for c in held}
            (root/"selection.json").write_text(json.dumps(selection))
            (root/"fit.json").write_text('{"training":[]}')
            for folder in (root, root/"dynamic", root/"s8-r0"):
                folder.mkdir(exist_ok=True)
                for c in held:
                    Image.new("L", (96, 96), 0 if folder != root/"s8-r0" else 255).save(
                        folder/(c+".png"))
            args = (root/"split.json", root, root, root, False)
            cards, report = compare(*args)
            self.assertEqual(sorted(card["dynamic"] for card in cards), [0, 1])
            self.assertEqual(report["tuned"], 0)
            (root/"fit.json").write_text(json.dumps(dict(training=["甲"])))
            with self.assertRaises(ValueError):
                compare(*args)
