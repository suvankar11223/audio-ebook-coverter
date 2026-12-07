"""All tests own disposable data; never connect tests to a deployment URL."""
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_storage = tempfile.TemporaryDirectory(prefix="katharu-tests-")
os.environ["APP_ENV"] = "test"
os.environ["DATA_BACKEND"] = "local"
os.environ["WORKSPACE_SIGNING_KEY"] = "test-only-workspace-key-never-use-for-deployment"
os.environ['SUPABASE_URL']=''
os.environ['SUPABASE_PUBLISHABLE_KEY']=''
os.environ['SUPABASE_SECRET_KEY']=''
os.environ["DATA_DIR"] = _storage.name
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_storage.name) / "tests.db")
os.environ["SARVAM_API_KEY"] = ""
os.environ["OPERATOR_TOKEN"] = "test-only-operator-token"


def pytest_unconfigure(config):
    if "app.database" in sys.modules:
        sys.modules["app.database"].engine.dispose()
    _storage.cleanup()
