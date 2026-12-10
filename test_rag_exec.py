import os
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent
pytestmark = pytest.mark.integration


def test_groq_rag_generation():
    if os.getenv("RUN_NETWORK_TESTS") != "1":
        pytest.skip("Set RUN_NETWORK_TESTS=1 to run the Groq integration check.")
    if not os.getenv("GROQ_API_KEY"):
        pytest.skip("GROQ_API_KEY is required for the Groq integration check.")

    completed = subprocess.run(
        [sys.executable, str(ROOT / "integration_rag_exec.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output[-6000:]
