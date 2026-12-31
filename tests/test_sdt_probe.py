"""Run with python tests/test_sdt_probe.py from the project root."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class Probe(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("torch"), "optional torch")
    def test_corrupt_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "checkpoint.pth").write_bytes(b"corrupt")
            proc = subprocess.run([sys.executable, "tools/sdt.py", tmp, "--out", str(root/"out")],
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("File mismatch: checkpoint.pth", proc.stderr)
            self.assertFalse((root / "out").exists())


if __name__ == "__main__":
    unittest.main()
