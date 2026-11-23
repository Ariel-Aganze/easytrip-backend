"""Runs scripts/check_api_contract.py when the web/mobile repos are checked out
next to this one (local dev). Skipped in CI, where only this repo exists."""

import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]
CLIENTS = [BACKEND.parent / "easytrip-web", BACKEND.parent / "easytrip-mobile"]


@pytest.mark.skipif(
    not any(p.exists() for p in CLIENTS), reason="client repos not checked out alongside"
)
def test_every_client_call_exists_in_backend_api():
    result = subprocess.run(
        [sys.executable, "scripts/check_api_contract.py"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
