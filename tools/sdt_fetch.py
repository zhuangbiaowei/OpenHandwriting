"""Download the pinned OH-018 inputs without fetching the full training archive."""
import argparse
import subprocess
import tempfile
import zipfile
from pathlib import Path

from sdt import REV, verify

ARCHIVE = "1-1XO8Mluy0Z9DVCpviWUPKfqZsHJ4f7z"
MODEL = "1OAjW463bVgreCuDKT_aT8a94Cx-53ZKu"
SIZE = 6077630871


def fetch(key, start, end):
    url = f"https://drive.usercontent.google.com/download?id={key}&export=download&confirm=t"
    size = end-start+1
    data = subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-filesize",
                                    str(size), "--range", f"{start}-{end}", url])
    if len(data) != size:
        raise ValueError("Unexpected Drive response, check revision or download quota")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    root = parser.parse_args().root
    root.mkdir(parents=True, exist_ok=False)
    subprocess.run(["git", "clone", "https://github.com/dailenson/SDT.git", root/"SDT"], check=True)
    subprocess.run(["git", "-C", root/"SDT", "checkout", "--detach", REV], check=True)
    with tempfile.TemporaryFile(dir=root) as stream:
        # Sparse ZIP containing the central directory and just the two required entries.
        stream.seek(SIZE-500000)
        stream.write(fetch(ARCHIVE, SIZE-500000, SIZE-1))
        with zipfile.ZipFile(stream) as archive:
            for entry in archive.infolist():
                if entry.filename.endswith(("/Chinese_content.pkl", "/test_style_samples/C045-f.pkl")):
                    start = entry.header_offset
                    stream.seek(start)
                    stream.write(fetch(ARCHIVE, start, start+entry.compress_size+700))
                    stream.flush()
                    (root/Path(entry.filename).name).write_bytes(archive.read(entry))
    (root/"checkpoint.pth").write_bytes(fetch(MODEL, 0, 273587030))
    verify(root)


if __name__ == "__main__":
    main()
