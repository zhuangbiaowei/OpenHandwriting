#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    "${PYTHON:-python3}" -m venv .venv
fi
py=.venv/bin/python
"$py" -c 'import sqlite3, sys
if sys.version_info < (3,12) or sqlite3.sqlite_version_info < (3,35):
    sys.exit("Requires Python 3.12+ and SQLite 3.35+")'
key=$("$py" - <<'PY'
import hashlib, pathlib, sys
h = hashlib.sha256(sys.version.encode())
root = pathlib.Path("frontend")
for p in sorted([pathlib.Path("requirements.txt"), *root.glob("*.json"),
                 root/"index.html", root/"vite.config.ts", *root.glob("src/**/*")]):
    if p.is_file():
        h.update(str(p).encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
print(h.hexdigest())
PY
)
stamp=.venv/studio-build
if [ "$(cat "$stamp" 2>/dev/null || true)" != "$key" ] || [ ! -s frontend/dist/index.html ]; then
    node -e 'const [a,b]=process.versions.node.split(".").map(Number); if(a<22 || (a===22 && b<12)) throw Error("Requires Node.js 22.12+")'
    rm -f "$stamp"
    "$py" -m pip install -r requirements.txt
    npm --prefix frontend ci --include=dev
    npm --prefix frontend run build
    echo "$key" > "$stamp"
fi
exec "$py" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
