import subprocess
import sys

import pytest


@pytest.mark.integration
def test_complete_local_workflow():
    result = subprocess.run([sys.executable,"scripts/check_workflow.py"],capture_output=True,text=True,timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
