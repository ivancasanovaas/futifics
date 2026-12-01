"""Tests of the generator (generate_site.py): the page is generated once per module."""
import base64, json, os, re, subprocess, sys
from itertools import combinations

import numpy as np
import openpyxl
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from scipy.stats import binom

import _env

_env.skip_module()
from network_models import simulate_jornada  # noqa: E402

PASSWORD = _env.PASSWORD
R = 20000


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    d = tmp_path_factory.mktemp("gen2")
    salida = d / "salida.html"
    env = dict(os.environ, UFSM_PASSWORD=PASSWORD)
    _env.generate(str(salida), extra=("--sims", str(R)))
    html = salida.read_text(encoding="utf-8")
    vault, _ = json.JSONDecoder().raw_decode(html[html.index('{"v": 1'):])
    b = base64.b64decode
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=b(vault["salt"]), iterations=vault["iter"]).derive(PASSWORD.encode())
    data = json.loads(AESGCM(key).decrypt(b(vault["iv"]), b(vault["ct"]), None))
    return html, vault, data


@pytest.fixture(scope="module")
def web8(tmp_path_factory):
    d = tmp_path_factory.mktemp("gen2b")
    datos = d / "datos.json"
    return _env.generate(str(d / "s.html"), str(datos), fotos=False, extra=("--jornadas", "8", "--sims", "500"))


def test_hasRot_respects_jornadas(web8):
    assert [j["id"] for j in web8["allJ"]] == [f"J{n}" for n in range(1, 9)]
    assert {j["id"] for j in web8["allJ"] if j["hasRot"]} == {"J8"}
    assert set(web8["combos"]) == {"J8"} and set(web8["signed"]) == {"J8"}


def test_dorsal_values_are_int(web):
    data = web[2]
    vals = list(data["netExclude"])
    for s in data["signed"].values():
        vals += [n["d"] for n in s["nodes"]] + [e[k] for l in ("pos", "neg") for e in s[l] for k in "ij"]
    for c in data["combos"].values():
        vals += c["coinc"]["players"] + [e[k] for e in c["coinc"]["pairs"] for k in "ij"]
        vals += [n["d"] for n in c["pooled"]["nodes"]] + [e[k] for l in ("pos", "neg") for e in c["pooled"][l] for k in "ij"]
    vals += [g["gol"] for g in data["goals"] if g["gol"] is not None]
    vals += [g["asistencia"] for g in data["goals"] if g["asistencia"] is not None]
    vals += [r["gol"] for r in data["ga"]["records"]] + [r["asistencia"] for r in data["ga"]["records"] if r["asistencia"] is not None]
    assert vals and all(type(v) is int for v in vals), {type(v) for v in vals}


def test_combo_keys(web):
    assert set(web[2]["combos"]) == {"J4", "J8", "J4+J8"}


def _pm(entries):
    return {(e["i"], e["j"]): e for e in entries}


def test_pooled_equals_sum(web):
    c = web[2]["combos"]
    a, b, ab = c["J4"]["pooled"], c["J8"]["pooled"], c["J4+J8"]["pooled"]
    assert ab["observed"] == a["observed"] + b["observed"]
    for layer in ("pos", "neg"):
        assert ab["N"][layer] == a["N"][layer] + b["N"][layer]
        pa, pb, pab = _pm(a[layer]), _pm(b[layer]), _pm(ab[layer])
        assert set(pab) == set(pa) | set(pb)
        # The overlap is the time together over every jornada, even where the pair has no entry in the layer.
        o = {(e["i"], e["j"]): e["o"] for e in c["J4+J8"]["coinc"]["pairs"]}
        for k, e in pab.items():
            assert e["w"] == pa.get(k, {}).get("w", 0) + pb.get(k, {}).get("w", 0)
            assert e["overlap"] == o[k]
            assert e["w"] >= 1
    sa, sb = {n["d"]: n["secs"] for n in a["nodes"]}, {n["d"]: n["secs"] for n in b["nodes"]}
    assert {n["d"]: n["secs"] for n in ab["nodes"]} == {d: sa.get(d, 0) + sb.get(d, 0) for d in set(sa) | set(sb)}


def test_pooled_p(web):
    for key, c in web[2]["combos"].items():
        p = c["pooled"]
        for layer in ("pos", "neg"):
            for e in p[layer]:
                assert e["q"] == pytest.approx(e["overlap"] / p["observed"])
                assert e["p"] == pytest.approx(binom.sf(e["w"] - 1, p["N"][layer], e["overlap"] / p["observed"]), rel=1e-9, abs=1e-12)
                assert e["rate40"] == pytest.approx(e["w"] / e["overlap"] * 2400)


def test_coinc_combo_sum(web):
    data = web[2]
    gk = set(data["netExclude"])
    sims = {}
    for jd in data["jornadas"]:
        s = simulate_jornada(jd, {str(g) for g in gk}, R=R, seed=jd["num"])
        sims[jd["id"]] = {(int(s["players"][i]), int(s["players"][j])): (s["obs"][n], s["sims"][:, n].astype(float))
                          for n, (i, j) in enumerate(s["pairs"])}
    cc = data["combos"]["J4+J8"]["coinc"]
    assert cc["R"] == R
    for e in cc["pairs"]:
        k = (e["i"], e["j"])
        tot = sum(sims[j].get(k, (0, np.zeros(R)))[1] for j in sims)
        o = sum(int(sims[j].get(k, (0, 0))[0]) for j in sims)
        assert e["o"] == o
        # E is rounded to 3 decimals
        assert e["E"] == pytest.approx(tot.mean(), rel=1e-6, abs=6e-4)
    singles = {j: {(e["i"], e["j"]): e["E"] for e in data["combos"][j]["coinc"]["pairs"]} for j in ("J4", "J8")}
    for e in cc["pairs"]:
        k = (e["i"], e["j"])
        assert e["E"] == pytest.approx(singles["J4"].get(k, 0) + singles["J8"].get(k, 0), rel=1e-6, abs=1.1e-3)
    assert cc["segments"] == sum(data["combos"][j]["coinc"]["segments"] for j in ("J4", "J8"))
    assert set(cc["players"]) == set(data["combos"]["J4"]["coinc"]["players"]) | set(data["combos"]["J8"]["coinc"]["players"])
    npl = len(cc["players"])
    assert len(cc["pairs"]) == npl * (npl - 1) // 2


def test_allJ(web):
    allJ = web[2]["allJ"]
    assert [j["id"] for j in allJ] == [f"J{n}" for n in range(1, 9)]
    assert [j["num"] for j in allJ] == list(range(1, 9))
    assert {j["id"] for j in allJ if j["hasRot"]} == {"J4", "J8"}
    assert all(set(j) == {"id", "num", "dia", "rival", "hasRot"} for j in allJ)
    nums = {g["jornada"] for g in web[2]["goals"]}
    assert nums == set(range(1, 9))
    assert len(web[2]["goals"]) > len([g for g in web[2]["goals"] if g["jornada"] in (4, 8)])


def test_vault_and_no_plaintext(web):
    html, vault, data = web
    assert set(vault) == {"v", "kdf", "iter", "salt", "iv", "ct"}
    assert {"allJ", "combos", "signed", "ga", "jornadas", "goals"} <= set(data)
    assert "sims" not in json.dumps(data["combos"]["J4"])
    assert PASSWORD not in html
    sin = re.sub(r"data:image/png;base64,[A-Za-z0-9+/=]+", "", html)
    sin = re.sub(r'"ct": "[^"]*"', "", sin)
    ws = openpyxl.load_workbook(_env.EXCEL)["plantilla"]
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[0] is None:
            continue
        for ap in [str(r[2]).strip()] + [w for w in str(r[2]).split() if len(w) > 3]:
            assert ap not in sin, ap


def test_too_many_rotation_jornadas_is_refused(tmp_path):
    # UFSM_MAX_ROT lowers the limit (8) so that the two real rotation jornadas already exceed it.
    r = subprocess.run([sys.executable, "-B", os.path.join(_env.GENERATOR, "generate_site.py"), _env.EXCEL,
                        os.path.join(_env.GENERATOR, "template.html"), str(tmp_path / "s.html"), "--logo", _env.LOGO, "--sims", "100"],
                       cwd=_env.REPO, capture_output=True, text=True, env={**os.environ, "UFSM_PASSWORD": PASSWORD, "UFSM_MAX_ROT": "1"})
    assert r.returncode != 0 and "--jornadas" in r.stderr and "at most 1" in r.stderr and not (tmp_path / "s.html").exists()
