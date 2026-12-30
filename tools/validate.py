"""Validate a complete OpenHandwriting JSONL manifest without network access."""
import argparse
import json
import math
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas/sample.schema.json").read_text(encoding="utf8"))
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA)
LEVELS = ["page", "line", "word", "character"]


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite number")
    return number


def errors(lines, assets=None):
    rows, groups = {}, {}
    for n, line in enumerate(lines, 1):
        try:
            row = json.loads(line, object_pairs_hook=unique_object,
                             parse_float=finite, parse_constant=finite)
        except ValueError as exc:
            yield f"{n}: {exc}"
            continue
        issues = list(VALIDATOR.iter_errors(row))
        if issues:
            for error in issues:
                yield f"{n}: {error.json_path}: {error.message}"
            continue
        key = row["sample_id"]
        if key in rows:
            yield f"{n}: duplicate sample_id {key}"
            continue
        rows[key] = (n, row)
        if row["split"] != "pending":
            group = "base" if row["split"] == "train" else "evaluation"
            if groups.setdefault(row["writer_id"], group) != group:
                yield f"{n}: writer leakage across train and evaluation"
        x, y, right, bottom = row["region_px"]
        if x >= right or y >= bottom:
            yield f"{n}: empty or reversed region_px"
        if row["granularity"] == "page" and (key != row["page_id"] or x or y):
            yield f"{n}: invalid page identity or origin"
        last = -1
        for stroke in row.get("trajectory", []):
            for point in stroke:
                if not (x <= point["x"] < right and y <= point["y"] < bottom):
                    yield f"{n}: point outside region"
                if point["t_ms"] < last:
                    yield f"{n}: time moved backwards"
                last = point["t_ms"]
        if "image" in row:
            name = row["image"]
            if name.strip() != name:
                yield f"{n}: invalid image path"
            if assets is not None:
                path = (assets / name).resolve()
                if not path.is_relative_to(assets.resolve()) or not path.is_file():
                    yield f"{n}: missing or unsafe image {name}"

    if not rows:
        yield "no valid records"
    for n, row in rows.values():
        if "parent_id" not in row:
            continue
        if row["parent_id"] not in rows:
            yield f"{n}: missing parent"
            continue
        parent = rows[row["parent_id"]][1]
        if LEVELS.index(parent["granularity"]) >= LEVELS.index(row["granularity"]):
            yield f"{n}: invalid parent level"
        for field in ("page_id", "writer_id", "language", "style", "split",
                      "consent_ref", "source", "image"):
            if parent.get(field) != row.get(field):
                yield f"{n}: parent mismatch on {field}"
        a, b, c, d = parent["region_px"]
        x, y, r, s = row["region_px"]
        if not (a <= x and b <= y and c >= r and d >= s):
            yield f"{n}: outside parent region"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--assets", type=Path, help="also check image paths under this root")
    args = parser.parse_args()
    try:
        with args.manifest.open(encoding="utf8") as stream:
            problems = list(errors(stream, args.assets))
    except (OSError, UnicodeError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 2
    for problem in problems:
        print(problem, file=sys.stderr)
    if not problems:
        print("OK", args.manifest)
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
