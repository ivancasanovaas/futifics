"""Runs the script-style Playwright tests (test_v2_*.py) as subprocesses; each exits non-zero on failure."""
import glob
import os
import subprocess
import sys

import pytest

import _env

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = sorted(glob.glob(os.path.join(HERE, "test_v2_*.py")))


@pytest.mark.parametrize("script", SCRIPTS, ids=[os.path.basename(s) for s in SCRIPTS])
def test_script(script):
    if _env.missing():
        pytest.skip("missing " + ", ".join(_env.missing()))
    r = subprocess.run([sys.executable, "-B", script], cwd=_env.REPO, capture_output=True, text=True, timeout=1800)
    assert r.returncode == 0, "\n".join(l for l in r.stdout.splitlines() if l.startswith("FAIL")) + r.stderr[-1500:]
