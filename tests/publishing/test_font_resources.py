import hashlib
import json
from pathlib import Path


def test_bundled_fonts_match_upstream_manifest():
    root=Path("app/static/fonts")
    manifest=json.loads((root/"provenance.json").read_text())
    for name,digest in manifest["sha256"].items():
        assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
    assert (root/"NotoSerifOriya.ttf").stat().st_size > 10000
    assert "SIL OPEN FONT LICENSE" in (root/"OFL-serif.txt").read_text()
