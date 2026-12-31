"""Select and copy one PNG per character without reading any original handwriting."""
import argparse
import json
import math
import shutil
from pathlib import Path
from preference import FEATURES, candidates


def pick(folder, model, chars, output):
    weights = model["model"]["final"]
    if (model["features"] != FEATURES or len(weights) != len(FEATURES)
            or not all(math.isfinite(v) for v in weights)):
        raise ValueError("Incompatible ranker")
    if not chars or not all("一" <= c <= "鿿" for c in chars):
        raise ValueError("Expected a sequence of Chinese characters")
    winners = {}
    for c in dict.fromkeys(chars):
        options = candidates(folder, c, ["single0", "mean", "tuned"], images=False)
        scores = {o["method"]:sum(a*b for a,b in zip(o["x"], weights, strict=True)) for o in options}
        winners[c] = dict(method=max(scores, key=scores.get), scores=scores)
    output.mkdir(parents=True, exist_ok=False)
    for c, result in winners.items():
        shutil.copyfile(folder/result["method"]/(c+".png"), output/(c+".png"))
    (output/"selection.json").write_text(json.dumps(winners,ensure_ascii=False,indent=2), encoding="utf-8")
    return winners


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("ranker",type=Path)
    parser.add_argument("chars")
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    pick(args.folder, json.loads(args.ranker.read_text(encoding="utf-8")), args.chars, args.output)
