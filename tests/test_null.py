import json
from itertools import combinations
from math import comb

import numpy as np
import pytest

import _env

_env.skip_module()
import network_models as nm  # noqa: E402

D = _env.datos()
J = {j["id"]: j for j in D["jornadas"]}
GK = {str(d) for d in D["netExclude"]}


def secs_per_player(segs):
    t = {}
    for s in segs:
        for d in s["gk"] + s["out"]:
            t[d] = t.get(d, 0) + s["dur"]
    return t


@pytest.fixture(scope="module")
def sim8():
    return nm.simulate_jornada(J["J8"], GK, R=20000, seed=0)


@pytest.mark.parametrize("jid", ["J4", "J8"])
def test_segments_cover_observed_time(jid):
    segs = nm.segments(J[jid], D["half"], gk=GK)
    r = nm.build_signed(J[jid], [], D["half"])
    assert sum(s["dur"] for s in segs) == r["observed"]
    for s in segs:
        assert len(s["gk"]) + len(s["out"]) == 5
        assert s["dur"] == s["start"] - s["end"] > 0
    odd = [(s["half"], s["start"], s["end"], len(s["gk"])) for s in segs if len(s["gk"]) != 1]
    # 1 GK + 4 outfield everywhere, except three J4 second-half segments at the end of the
    # match with no goalkeeper on court (5 outfield players); the model keeps those counts
    if jid == "J8":
        assert odd == []
    else:
        assert odd == [(2, 256, 122, 0), (2, 116, 96, 0), (2, 80, 66, 0)]
    # each player's time equals the on-court time from build_signed
    assert secs_per_player(segs) == {n["d"]: n["secs"] for n in r["nodes"]}


@pytest.mark.parametrize("jid", ["J4", "J8"])
def test_fit_matches_times(jid):
    segs = nm.segments(J[jid], D["half"], gk=GK)
    t = secs_per_player(segs)
    roles = {d: "gk" if d in GK else "out" for d in t}
    w = nm.fit_weights(segs, roles, t)
    E = nm.expected_times(segs, roles, w)
    for d in t:
        assert np.isfinite(w[d])
        assert abs(E[d] - t[d]) <= 0.01 * t[d], (d, E[d], t[d])


@pytest.mark.parametrize("jid", ["J4", "J8"])
def test_sim_lineup_sizes(jid, sim8):
    segs = nm.segments(J[jid], D["half"], gk=GK)
    sim = sim8 if jid == "J8" else nm.simulate_jornada(J[jid], GK, R=2000, seed=0)
    pl, pairs, sims = sim["players"], sim["pairs"], sim["sims"]
    assert sim["segments"] == len(segs)
    # every draw keeps each segment's size: sum over pairs = sum dur * C(n, 2)
    total = sum(s["dur"] * comb(len(s["gk"]) + len(s["out"]), 2) for s in segs)
    assert (sims.sum(1) == total).all()
    # at most one goalkeeper per segment: goalkeeper pairs never coincide
    gg = [p for p, (i, j) in enumerate(pairs) if pl[i] in GK and pl[j] in GK]
    assert gg and (sims[:, gg] == 0).all()
    # goalkeeper-outfield time per draw = sum dur * k_gk * k_out (per-role counts kept)
    go = [p for p, (i, j) in enumerate(pairs) if (pl[i] in GK) != (pl[j] in GK)]
    assert (sims[:, go].sum(1) == sum(s["dur"] * len(s["gk"]) * len(s["out"]) for s in segs)).all()


@pytest.mark.parametrize("jid", ["J4", "J8"])
def test_obs_equals_rotation_overlap(jid, sim8):
    j = J[jid]
    sim = sim8 if jid == "J8" else nm.simulate_jornada(j, GK, R=10, seed=0)
    pl, pairs, obs = sim["players"], sim["pairs"], sim["obs"]
    # overlap computed independently, second by second, from the ok rotations
    ov = {}
    for rots in nm._rotaciones(j).values():
        for c in range(D["half"]):
            on = sorted({d for d, entra, sale in rots if sale <= c < entra}, key=int)
            for a, b in combinations(on, 2):
                ov[a, b] = ov.get((a, b), 0) + 1
    assert {(pl[i], pl[k]): int(o) for (i, k), o in zip(pairs, obs)} == \
        {(pl[i], pl[k]): ov.get((pl[i], pl[k]), 0) for i, k in pairs}
    # and it matches build_signed's overlap on its goal edges
    r = nm.build_signed(j, [g for g in D["goals"] if g["jornada"] == j["num"]], D["half"])
    for e in r["pos"] + r["neg"]:
        assert obs[pairs.index((pl.index(e["i"]), pl.index(e["j"])))] == e["overlap"]
    assert [int(d) for d in pl] == sorted(int(n["d"]) for n in r["nodes"])
    assert all(i < k for i, k in pairs) and len(pairs) == comb(len(pl), 2)


def test_pvalue_definition():
    sims = np.array([[0, 10], [2, 10], [4, 10], [6, 10], [8, 10]])
    obs = np.array([8, 10])
    s = nm.coinc_summary(obs, sims)
    # pair 0: E = 4, |sims - E| = 4 2 0 2 4 >= 4 -> 2 draws
    assert s[0]["E"] == 4
    assert s[0]["sd"] == pytest.approx(np.std([0, 2, 4, 6, 8], ddof=1))
    assert s[0]["z"] == pytest.approx(4 / s[0]["sd"])
    assert s[0]["p"] == pytest.approx(3 / 6)
    # pair 1: sd = 0 -> z = 0, all draws tie -> p = 1
    assert s[1]["z"] == 0 and s[1]["p"] == 1


def test_seed_stability(sim8):
    other = nm.simulate_jornada(J["J8"], GK, R=20000, seed=1)
    E0, E1 = sim8["sims"].mean(0), other["sims"].mean(0)
    m = E0 > 60
    assert m.any()
    # 2 % of E, or 4 Monte Carlo standard errors of the difference for low-E pairs
    # (at R = 20000 a pair with E ~ 100 s and SD ~ 100 s has SE(diff) ~ 1 s)
    se = np.sqrt(2 * sim8["sims"].var(0, ddof=1) / len(sim8["sims"]))
    tol = np.maximum(0.02 * E0, 4 * se)
    assert (np.abs(E1[m] - E0[m]) <= tol[m]).all()
    assert (np.abs(E1[m] - E0[m]) <= 0.02 * E0[m]).mean() > 0.9
    # the seed is actually used: different draws, and different means for most pairs
    assert not np.array_equal(sim8["sims"], other["sims"])
    var = sim8["sims"].var(0) > 0
    assert (E0[var] != E1[var]).mean() > 0.9
    # and the same seed reproduces the same draws
    again = nm.simulate_jornada(J["J8"], GK, R=20000, seed=0)
    assert np.array_equal(sim8["sims"], again["sims"])
