"""Shared setup for the tests: private inputs come from environment variables.

UFSM_EXCEL     path to the private Excel workbook (ufsm.xlsx)
UFSM_FOTOS     path to fotos.json written by generator/crop_faces.py
UFSM_LOGO      path to the club crest (PNG)
UFSM_PASSWORD  passphrase used to encrypt the page (never stored in the repository)

Without all four, every test skips.
"""
import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATOR = os.path.join(REPO, "generator")
sys.path.insert(0, GENERATOR)

EXCEL = os.environ.get("UFSM_EXCEL")
FOTOS = os.environ.get("UFSM_FOTOS")
LOGO = os.environ.get("UFSM_LOGO")
PASSWORD = os.environ.get("UFSM_PASSWORD")
TMP = tempfile.gettempdir()


def missing():
    """Names of the unset or non-existent inputs."""
    bad = [n for n, v in (("UFSM_PASSWORD", PASSWORD),) if not v]
    bad += [n for n, v in (("UFSM_EXCEL", EXCEL), ("UFSM_FOTOS", FOTOS), ("UFSM_LOGO", LOGO)) if not (v and os.path.isfile(v))]
    return bad


def skip_script():
    """For script-style tests: print a message and exit 0 when inputs are missing."""
    if missing():
        print("SKIP: missing " + ", ".join(missing()))
        sys.exit(0)
    return PASSWORD


def skip_module():
    """For pytest modules: skip the whole module when inputs are missing."""
    if missing():
        import pytest
        pytest.skip("missing " + ", ".join(missing()), allow_module_level=True)


def generate(out, datos=None, excel=None, fotos=True, extra=()):
    """Run generator/generate_site.py from the repository root; return the clear-text data if `datos` is given."""
    cmd = [sys.executable, "-B", os.path.join(GENERATOR, "generate_site.py"), excel or EXCEL,
           os.path.join(GENERATOR, "template.html"), out, "--logo", LOGO]
    if fotos:
        cmd += ["--fotos", FOTOS]
    if datos:
        cmd += ["--datos", datos]
    subprocess.run(cmd + list(extra), cwd=REPO, check=True, env={**os.environ, "UFSM_PASSWORD": PASSWORD},
                   stdout=subprocess.DEVNULL)
    return json.load(open(datos, encoding="utf-8")) if datos else None


_cache = {}


def datos():
    """Clear-text data of the page (players, goals, jornadas, half, netExclude), generated once with few simulations."""
    if "d" not in _cache:
        _cache["d"] = generate(os.path.join(TMP, "futifics_test_datos.html"), os.path.join(TMP, "futifics_test_datos.json"),
                               extra=("--sims", "200"))
    return _cache["d"]
