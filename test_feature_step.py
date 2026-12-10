import os
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent
pytestmark = pytest.mark.integration


def test_deployed_feature_workflow():
    if os.getenv("RUN_NETWORK_TESTS") != "1":
        pytest.skip("Set RUN_NETWORK_TESTS=1 to run deployed-service checks.")

    completed = subprocess.run(
        [sys.executable, str(ROOT / "integration_feature_step.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output[-6000:]
    assert "[FAIL]" not in output, output[-6000:]
