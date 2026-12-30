import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from tools.validate import ROOT, errors


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.rows = [json.loads(s) for s in
                     (ROOT / "examples/samples.jsonl").read_text(encoding="utf8").splitlines()]

    def check(self, rows, expected=None, assets=None):
        issues = list(errors(map(json.dumps, rows), assets))
        if expected is None:
            self.assertEqual([], issues)
        else:
            self.assertIn(expected, "\n".join(issues))

    def test_languages_and_forward_references(self):
        self.assertEqual({r["language"] for r in self.rows}, {"zh-CN", "en", "ja", "ko", "ar"})
        self.check(reversed(self.rows))

    def test_required_and_version(self):
        for field in ["consent_ref", "scripts", "image", "writer_id"]:
            row = self.rows[0].copy()
            del row[field]
            self.check([row], field)
        self.check([dict(self.rows[0], version="9")], "version")

    def test_parent_and_split(self):
        page, line = self.rows[:2]
        self.check([line], "missing parent")
        self.check([page, page], "duplicate sample_id")
        self.check([page, dict(line, split="test")], "mismatch on split")
        self.check([page, dict(line, language="ja")], "mismatch on language")
        self.check([page, dict(line, parent_id=line["sample_id"])], "parent level")

    def test_leakage(self):
        a = self.rows[0]
        b = dict(a, page_id="p2", sample_id="p2", image="p2.png", split="test")
        self.check([a, b])
        self.check([a, dict(b, split="train")], "writer leakage")

    def test_geometry(self):
        a, b = self.rows[:2]
        self.check([a, dict(b, region_px=[5, 5, 3, 3])], "reversed")
        self.check([a, dict(b, region_px=[0, 0, 601, 150])], "outside parent")

    def test_review(self):
        a = dict(self.rows[0], reviewed=False)
        self.check([a], "pending")
        self.check([dict(a, split="pending")])

    def test_trajectory(self):
        a = self.rows[3]
        point = a["trajectory"][1][0]
        for field, value, msg in [("t_ms", 10, "backwards"), ("x", 600, "outside region"),
                                  ("pressure", 1.2, "pressure")]:
            with self.subTest(field=field):
                point[field] = value
                self.check([a], msg)
                del point[field]
                point.update(t_ms=80, x=70)
        del a["trajectory"]
        self.check([a], "trajectory")

    def test_assets(self):
        row = self.rows[0]
        self.check([dict(row, image="../private.png")], "image")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.check([row], "missing", root)
            (root / row["image"]).touch()
            self.check([row], assets=root)

    def test_json(self):
        for content in [[], ["{"], ['{"x":1,"x":2}'], ["NaN"], ["1e500"]]:
            self.assertTrue(list(errors(content)))
