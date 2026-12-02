"""
build_site.py - build the encrypted data file for the Tag History web app.

    python tools/build_site.py --export historic_tags.xlsx --passcode ABCD-EFGH
    python tools/build_site.py --json tag_history.json     --passcode ABCD-EFGH

Writes public/data.bin (gzip + AES-256-GCM, key from PBKDF2-SHA256) and bumps the
service-worker cache version so phones pick up new app files.
Commit + push -> Vercel redeploys automatically.

Passcode rule: case-insensitive, spaces and '-' ignored (same rule in app.js).
Changing the passcode means every phone has to enter the new one once.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import struct
import sys

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, "public")
MAGIC = b"THS1"
ITERATIONS = 300_000
SALT = hashlib.sha256(b"hkw3-tag-history/v1").digest()[:16]  # fixed app salt -> saved keys survive data updates
SHELL = ["index.html", "app.css", "app.js", "manifest.webmanifest", "icons/icon.svg",
         "icons/icon-192.png", "icons/icon-512.png", "icons/icon-512-maskable.png", "icons/apple-touch-icon.png"]


def norm_pass(p: str) -> str:
    return re.sub(r"[\s\-]", "", p).upper()


def encrypt(payload: bytes, passcode: str) -> bytes:
    kdf = PBKDF2HMAC(algorithm=SHA256(), length=32, salt=SALT, iterations=ITERATIONS)
    key = kdf.derive(norm_pass(passcode).encode())
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, gzip.compress(payload, 9, mtime=0), None)
    return MAGIC + struct.pack(">I", ITERATIONS) + SALT + iv + ct


def load_data(args) -> dict:
    if args.json:
        with open(args.json, encoding="utf-8") as f:
            return json.load(f)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_tag_history as bt
    import tempfile
    objs = bt.load(args.export)
    bt.analyse(objs)
    tmp = os.path.join(tempfile.mkdtemp(), "tag_history.json")
    bt.export_json(objs, os.path.basename(args.export), tmp)
    with open(tmp, encoding="utf-8") as f:
        return json.load(f)


def bump_sw():
    h = hashlib.sha256()
    for rel in SHELL:
        with open(os.path.join(PUBLIC, rel), "rb") as f:
            h.update(f.read())
    ver = h.hexdigest()[:10]
    path = os.path.join(PUBLIC, "sw.js")
    with open(path, encoding="utf-8") as f:
        src = f.read()
    src = re.sub(r"const V = 'th-shell-[^']*';", f"const V = 'th-shell-{ver}';", src)
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    return ver


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--export", help="raw DB export .xlsx (Tabla / Id / LastTag / OldTags)")
    src.add_argument("--json", help="tag_history.json from build_tag_history.py")
    ap.add_argument("--passcode", required=True)
    a = ap.parse_args()
    if len(norm_pass(a.passcode)) < 8:
        raise SystemExit("Use a passcode with at least 8 letters/digits.")
    data = load_data(a)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    blob = encrypt(raw, a.passcode)
    with open(os.path.join(PUBLIC, "data.bin"), "wb") as f:
        f.write(blob)
    print(f"data.bin: {len(blob):,} bytes, {len(data['objects']):,} objects, generated {data['generated']}")
    print("service worker version:", bump_sw())
