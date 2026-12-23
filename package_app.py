"""Build a source archive from an explicit allowlist. Never include credentials or accounts."""

from pathlib import Path
import zipfile, hashlib

root = Path(__file__).resolve().parent
files = [
    "README.md",
    "Start Better YouTube.cmd",
    "app.py",
    "engine.py",
    "storage.py",
    "evaluate.py",
    "queries.tsv",
    "requirements.txt",
    "requirements-dev.txt",
    "browser_check.py",
    "tests/test_app.py",
    "templates/hub.html",
    "static/hub.css",
    "static/hub.js",
    ".env.example",
    ".gitignore",
    "package_app.py",
    "reports/browser.txt",
    "reports/retrieval.json",
    "reports/databases.txt",
    "reports/embed_check.txt",
    "reports/local.txt",
    "reports/polyglot.txt",
]
files.extend(
    p.relative_to(root).as_posix() for p in sorted((root / "data/test").glob("*.json"))
)
path = root / "Better-YouTube-v1.zip"
if path.exists():
    raise SystemExit("Archive exists. Move it aside or choose a new filename first.")
with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:
    for name in files:
        p = root / name
        assert not p.is_symlink() and p.resolve().is_relative_to(root)
        z.write(p, "Better-YouTube/" + name)
with zipfile.ZipFile(path) as z:
    assert z.testzip() is None
    print(
        "files",
        len(z.namelist()),
        "bytes",
        path.stat().st_size,
        "sha256",
        hashlib.sha256(path.read_bytes()).hexdigest(),
    )
