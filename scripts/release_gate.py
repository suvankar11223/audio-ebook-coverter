"""A failing gate is intentional until the real production components exist."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.operations import PRODUCTION_BLOCKERS

if __name__ == "__main__":
    print(json.dumps({"public_release_ready": not PRODUCTION_BLOCKERS, "blocking_requirements": PRODUCTION_BLOCKERS}, indent=2))
    raise SystemExit(1 if PRODUCTION_BLOCKERS else 0)
