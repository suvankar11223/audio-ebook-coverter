"""Fetch redistributable OFL fonts from a pinned, official upstream revision."""
import hashlib
import json
from pathlib import Path
import urllib.request

REVISION = "4662aa00aa3cbe69de11428b65ead922c2ab9683"
FILES = {
    "NotoSerifOriya.ttf": "ofl/notoseriforiya/NotoSerifOriya%5Bwght%5D.ttf",
    "NotoSansOriya.ttf": "ofl/notosansoriya/NotoSansOriya%5Bwdth,wght%5D.ttf",
    "OFL-serif.txt": "ofl/notoseriforiya/OFL.txt",
    "OFL-sans.txt": "ofl/notosansoriya/OFL.txt",
}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1] / "app/static/fonts"
    root.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name, upstream in FILES.items():
        url = f"https://raw.githubusercontent.com/google/fonts/{REVISION}/{upstream}"
        with urllib.request.urlopen(url, timeout=30) as response:
            content = response.read()
        (root / name).write_bytes(content)
        hashes[name] = hashlib.sha256(content).hexdigest()
    (root / "provenance.json").write_text(json.dumps({"upstream": "https://github.com/google/fonts", "commit": REVISION, "sha256": hashes}, indent=2), encoding="utf-8")
    print("Vendored two Odia fonts and their OFL licenses at pinned upstream revision.")
