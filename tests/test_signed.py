import itertools

import _env

_env.skip_module()
from scipy.stats import binom  # noqa: E402

import network_models as signed  # noqa: E402

D = _env.datos()
J = {j["id"]: j for j in D["jornadas"]}
GOALS = D["goals"]

def run(jid):
    j = J[jid]
    return signed.build_signed(j, [g for g in GOALS if g["jornada"] == j["num"]], D["half"])

def test_on_court_J4_136():
    r = run("J4")
    g = next(g for g in r["goals"] if g["half"] == 2 and g["clock"] == 96)
    assert sorted(g["onCourt"], key=int) == ["3", "9", "10", "11", "14"]
    assert set(g["subOut"]) == {"9", "10", "11"}
    assert set(g["subIn"]) == {"2", "13", "19"}

def test_all_15_goals_five_players():
    n = 0
    for jid in J:
        for g in run(jid)["goals"]:
            assert len(g["onCourt"]) == 5
            n += 1
    assert n == 15

def test_no_ambiguous_current_data():
    for jid in J:
        assert all(g["ambiguous"] is None for g in run(jid)["goals"])

def test_gap_goal_is_ambiguous():
    j = J["J4"]
    fake = {"tipo": "favor", "gol": 9, "asistencia": 5, "jornada": 4, "half": 2,
            "clock": 960, "t": 1440, "exact": True}
    r = signed.build_signed(j, [fake], D["half"])
    assert r["goals"][0]["ambiguous"] == "gap"
    assert r["N"] == {"pos": 0, "neg": 0} and r["pos"] == []
    assert r["observed"] == 2400 - 381

def test_inexact_and_count():
    j = J["J4"]
    g = {"tipo": "contra", "gol": 0, "asistencia": 0, "jornada": 4, "half": None,
         "clock": None, "t": None, "exact": False}
    assert signed.build_signed(j, [g], D["half"])["goals"][0]["ambiguous"] == "inexact"

def test_weights_J8():
    r = run("J8")
    assert r["N"] == {"pos": 8, "neg": 1}
    assert sum(e["w"] for e in r["pos"]) == 80
    assert sum(e["w"] for e in r["neg"]) == 10
    assert r["observed"] == 2400
    for e in r["pos"] + r["neg"]:
        assert int(e["i"]) < int(e["j"]) and e["w"] >= 1

def test_weights_J4():
    r = run("J4")
    assert sum(e["w"] for e in r["pos"]) == 30
    assert sum(e["w"] for e in r["neg"]) == 30

def test_pvalue_matches_bruteforce():
    r = run("J8")
    e = max(r["pos"], key=lambda e: e["w"])
    n = r["N"]["pos"]
    p = sum(
        len(list(itertools.combinations(range(n), k))) * e["q"] ** k * (1 - e["q"]) ** (n - k)
        for k in range(e["w"], n + 1)
    )
    assert abs(p - e["p"]) < 1e-12
    assert abs(e["rate40"] - e["w"] / e["overlap"] * 2400) < 1e-9
    assert abs(e["q"] - e["overlap"] / r["observed"]) < 1e-12
    assert abs(e["p"] - binom.sf(e["w"] - 1, n, e["q"])) < 1e-12

def test_nodes():
    r = run("J8")
    assert all(n["secs"] > 0 for n in r["nodes"])
    assert {"d", "secs"} == set(r["nodes"][0])
