"""Network models of a jornada.

- build_signed: signed goal network (who was on court at each goal, and weights per pair).
- segments / fit_weights / simulate_jornada / coinc_summary: null model of the on-court
  coincidence network (resampling by segments with conditional Poisson sampling).

Clock convention (countdown, 20:00 = 1200 -> 0): an ok rotation covers the seconds
c with exit <= c < entry. So at a goal with clock c, whoever leaves at that second
(exit == c) counts as on court and whoever enters (entry == c) does not. The page uses
the same convention.
"""
import json
import warnings
from itertools import combinations

import numpy as np
from scipy.stats import binom


def _rotaciones(jornada):
    """Return {half: [(shirt number, entry, exit), ...]} with ok rotations only."""
    out = {}
    for h in jornada["halves"]:
        out[h["half"]] = [(d, r["entra"], r["sale"])
                          for d, rots in h["players"].items()
                          for r in rots if r["status"] == "ok"]
    return out


def _cobertura(rots, half):
    """Number of players on court at each second c (index = clock c)."""
    n = [0] * half
    for _, entra, sale in rots:
        for c in range(sale, entra):
            n[c] += 1
    return n


def build_signed(jornada, goals, half=1200):
    rot = _rotaciones(jornada)
    cob = {h: _cobertura(r, half) for h, r in rot.items()}

    # stretches with no data (descending clock) and observed seconds
    gaps, gap_secs = [], 0
    for h in sorted(cob):
        c = half - 1
        while c >= 0:
            if cob[h][c] == 0:
                e = c
                while e >= 0 and cob[h][e] == 0:
                    e -= 1
                gaps.append({"half": h, "from": c + 1, "to": e + 1})
                gap_secs += c - e
                c = e
            else:
                c -= 1
    observed = len(cob) * half - gap_secs

    # time on court per player and per pair (observed seconds only)
    secs, overlap = {}, {}
    for h, rots in rot.items():
        en_pista = [set() for _ in range(half)]
        for d, entra, sale in rots:
            for c in range(sale, entra):
                en_pista[c].add(d)
        for quinteto in en_pista:
            for d in quinteto:
                secs[d] = secs.get(d, 0) + 1
            for a, b in combinations(sorted(quinteto, key=int), 2):
                overlap[(a, b)] = overlap.get((a, b), 0) + 1

    out_goals = []
    pesos = {"favor": {}, "contra": {}}
    N = {"favor": 0, "contra": 0}
    for k, g in enumerate(goals):
        h, c = g.get("half"), g.get("clock")
        item = {"id": k, "tipo": g["tipo"], "half": h, "clock": c, "t": g.get("t"),
                "onCourt": [], "subOut": [], "subIn": [], "ambiguous": None}
        if not g.get("exact") or h not in rot or c is None:
            item["ambiguous"] = "inexact"
        elif not (0 <= c < half) or cob[h][c] == 0:
            item["ambiguous"] = "gap"
        else:
            on = sorted((d for d, entra, sale in rot[h] if sale <= c < entra), key=int)
            item["onCourt"] = on
            item["subOut"] = sorted((d for d, _, sale in rot[h] if sale == c), key=int)
            item["subIn"] = sorted((d for d, entra, _ in rot[h] if entra == c), key=int)
            if len(on) != 5:
                item["ambiguous"] = "count"
            elif g.get("conflict"):           # the source's own five disagrees with its substitution log
                item["ambiguous"] = "conflict"
            else:
                N[g["tipo"]] += 1
                for par in combinations(on, 2):
                    pesos[g["tipo"]][par] = pesos[g["tipo"]].get(par, 0) + 1
        out_goals.append(item)

    def capa(tipo):
        res = []
        for (i, j), w in sorted(pesos[tipo].items(), key=lambda x: (int(x[0][0]), int(x[0][1]))):
            o = overlap.get((i, j), 0)
            q = o / observed
            res.append({"i": i, "j": j, "w": w, "overlap": o, "q": q,
                        "p": float(binom.sf(w - 1, N[tipo], q)),
                        "rate40": w / o * 2400 if o else None})
        return res

    return {"observed": observed, "gaps": gaps, "goals": out_goals,
            "nodes": [{"d": d, "secs": s} for d, s in sorted(secs.items(), key=lambda x: int(x[0])) if s > 0],
            "pos": capa("favor"), "neg": capa("contra"),
            "N": {"pos": N["favor"], "neg": N["contra"]}}


# ---------------------------------------------------------------------------
# Null model of the coincidence network
#
# Each half is cut into segments of constant lineup (stretches with no data are
# dropped). In each simulated match every segment receives, independently,
# k_gk goalkeepers among the jornada's goalkeepers and k_out outfield players among the
# outfield players, with k the number observed in that segment. The draw is conditional
# Poisson: P(S) ∝ Π_{i∈S} w_i with |S| = k. The weights are fitted so that each player's
# expected time equals the observed time.

GK_DEFAULT = frozenset({"1", "13"})


def segments(jornada, half_len=1200, gk=GK_DEFAULT):
    """Segments of constant lineup: [{half, start, end, dur, gk, out}], clock start > end.

    A segment covers the seconds c with end <= c < start (same convention as build_signed).
    """
    gk = {str(d) for d in gk}
    segs = []
    for h, rots in sorted(_rotaciones(jornada).items()):
        en_pista = [set() for _ in range(half_len)]
        for d, entra, sale in rots:
            for c in range(sale, entra):
                en_pista[c].add(d)
        c = half_len - 1
        while c >= 0:
            if not en_pista[c]:
                c -= 1
                continue
            e = c
            while e - 1 >= 0 and en_pista[e - 1] == en_pista[c]:
                e -= 1
            on = sorted(en_pista[c], key=int)
            segs.append({"half": h, "start": c + 1, "end": e, "dur": c + 1 - e,
                         "gk": [d for d in on if d in gk], "out": [d for d in on if d not in gk]})
            c = e - 1
    return segs


def _role_durations(segs, role):
    """{k: total duration of the segments with k players of that role}."""
    key = "gk" if role == "gk" else "out"
    D = {}
    for s in segs:
        k = len(s[key])
        if k:
            D[k] = D.get(k, 0) + s["dur"]
    return D


def _subset_table(n, k, logw):
    """Subsets of size k of range(n) and their probability ∝ Π w (in log to avoid overflow)."""
    if k > n:
        raise ValueError(f"segment with {k} players of a role that only has {n}")
    subs = np.array(list(combinations(range(n), k)), dtype=np.intp).reshape(-1, k)
    lp = logw[subs].sum(1)
    # w = 0 (log w = -inf) for players with 0 s: if every subset contains one (fewer than
    # k players with w > 0), all probabilities are 0 and normalizing would give NaN
    if not np.isfinite(lp.max()):
        raise ValueError(f"no subset of size {k} has positive weight (fewer than {k} players with time > 0)")
    lp = lp - lp.max()
    p = np.exp(lp)
    return subs, p / p.sum()


def _inclusion(n, k, logw):
    """First-order inclusion probabilities π_i of the conditional Poisson."""
    subs, p = _subset_table(n, k, logw)
    pi = np.zeros(n)
    np.add.at(pi, subs.ravel(), np.repeat(p, k))
    return pi


def _by_role(roles):
    return {r: sorted((d for d, x in roles.items() if x == r), key=int) for r in ("gk", "out")}


def _expected(segs, role, logw):
    E = np.zeros(len(logw))
    for k, dur in _role_durations(segs, role).items():
        E += dur * _inclusion(len(logw), k, logw)
    return E


def fit_weights(segs, roles, t_obs, max_iter=200, tol=1e-4):
    """Weights w_i per role (iterative scaling) with E[t_i] = Σ_segments dur·π_i = observed t_i.

    roles: {shirt number: "gk" | "out"}. A player with 0 s gets w = 0. If a player would
    have to be in every segment (π = 1), the weight grows up to the cap and π ends ≈ 1.
    """
    LOGCAP = 50.0
    w = {}
    for role, players in _by_role(roles).items():
        if not players:
            continue
        t = np.array([t_obs.get(d, 0) for d in players], dtype=float)
        live = t > 0
        logw = np.where(live, 0.0, -np.inf)
        ok = False
        for _ in range(max_iter):
            E = _expected(segs, role, logw)
            rel = np.abs(E[live] - t[live]) / t[live]
            if rel.max() < tol:
                ok = True
                break
            logw[live] += np.log(t[live] / np.maximum(E[live], 1e-300))
            logw[live] -= logw[live].mean()
            logw[live] = np.clip(logw[live], -LOGCAP, LOGCAP)
        if not ok:
            E = _expected(segs, role, logw)  # error after the last update
            rel = np.abs(E[live] - t[live]) / t[live]
            bad = [d for d, r in zip((d for d, l in zip(players, live) if l), rel) if r >= tol]
            warnings.warn(f"fit_weights ({role}): did not converge for {', '.join(bad)}, "
                          f"max rel. error {rel.max():.2e}")
        for d, lw in zip(players, logw):
            w[d] = float(np.exp(lw))
    return w


def expected_times(segs, roles, w):
    """Expected time per player under the model with weights w."""
    out = {}
    for role, players in _by_role(roles).items():
        if players:
            with np.errstate(divide="ignore"):
                logw = np.log(np.array([w[d] for d in players]))
            out.update(zip(players, _expected(segs, role, logw)))
    return out


def simulate_jornada(jornada, gk, R=20000, seed=0, half_len=1200):
    """Simulate R matches of the jornada and return the time together of each pair.

    Returns {"players", "pairs" [(i, j)] with i < j indices into players, "obs" [P],
    "sims" [R, P] int32 (segundos), "segments"}.
    """
    gk = {str(d) for d in gk}
    segs = segments(jornada, half_len, gk)
    t = {}
    for s in segs:
        for d in s["gk"] + s["out"]:
            t[d] = t.get(d, 0) + s["dur"]
    players = sorted(t, key=int)
    idx = {d: n for n, d in enumerate(players)}
    pairs = list(combinations(range(len(players)), 2))
    I = np.array([i for i, _ in pairs], dtype=np.intp)
    J = np.array([j for _, j in pairs], dtype=np.intp)

    roles = {d: "gk" if d in gk else "out" for d in players}
    w = fit_weights(segs, roles, t)
    by_role = _by_role(roles)

    # subset table per (role, k): subset -> player incidence and probabilities
    tables = {}
    for role, pl in by_role.items():
        if not pl:
            continue
        with np.errstate(divide="ignore"):
            logw = np.log(np.array([w[d] for d in pl]))
        cols = np.array([idx[d] for d in pl], dtype=np.intp)
        for k in _role_durations(segs, role):
            subs, p = _subset_table(len(pl), k, logw)
            inc = np.zeros((len(subs), len(players)), dtype=bool)
            inc[np.arange(len(subs))[:, None], cols[subs]] = True
            tables[role, k] = (inc, p)

    rng = np.random.default_rng(seed)
    sims = np.zeros((R, len(pairs)), dtype=np.int32)
    obs = np.zeros(len(pairs), dtype=np.int64)
    for s in segs:
        on = np.zeros(len(players), dtype=bool)
        on[[idx[d] for d in s["gk"] + s["out"]]] = True
        obs += s["dur"] * (on[I] & on[J])
        M = np.zeros((R, len(players)), dtype=bool)
        for role, key in (("gk", "gk"), ("out", "out")):
            k = len(s[key])
            if k:
                inc, p = tables[role, k]
                M |= inc[rng.choice(len(p), size=R, p=p)]
        sims += np.int32(s["dur"]) * (M[:, I] & M[:, J])
    return {"players": players, "pairs": pairs, "obs": obs, "sims": sims, "segments": len(segs)}


def coinc_summary(obs, sims):
    """Per pair: E, SD, z = (obs − E)/SD (0 if SD = 0) and two-sided Monte Carlo p
    p = (1 + #{|sims − E| ≥ |obs − E|}) / (1 + R)."""
    obs = np.asarray(obs, dtype=float)
    sims = np.asarray(sims, dtype=float)
    R = sims.shape[0]
    E = sims.mean(0)
    sd = sims.std(0, ddof=1)
    dev = np.abs(obs - E)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(sd > 0, (obs - E) / np.where(sd > 0, sd, 1), 0.0)
    hits = (np.abs(sims - E) >= dev - 1e-9).sum(0)
    p = (1 + hits) / (1 + R)
    return [{"E": float(e), "sd": float(s), "z": float(zz), "p": float(pp)}
            for e, s, zz, pp in zip(E, sd, z, p)]


if __name__ == "__main__":
    # quick check: python3 network_models.py datos.json (the clear-text data written by generate_site.py --datos)
    import sys
    D = json.load(open(sys.argv[1]))
    for j in D["jornadas"]:
        r = build_signed(j, [g for g in D["goals"] if g["jornada"] == j["num"]], D["half"])
        print(j["id"], "observed", r["observed"], "N", r["N"],
              "sum w+", sum(e["w"] for e in r["pos"]), "sum w-", sum(e["w"] for e in r["neg"]),
              "ambiguous", [g["id"] for g in r["goals"] if g["ambiguous"]])
