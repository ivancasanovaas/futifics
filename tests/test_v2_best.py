"""Section 5 optimal lineup: the page's choice equals an independent Python brute force (shrunk per-40 net balance)."""
import itertools, json, os, subprocess, sys
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env

PW = _env.skip_script()
MATCH = os.environ.get("UFSM_MATCH")   # optional: an IQFUTSAL match export (e.g. ufsm_j10.xlsx)
HTML = os.path.join(_env.TMP, "futifics_best.html")
D = _env.generate(HTML, os.path.join(_env.TMP, "futifics_best.json"), extra=["--match", MATCH] if MATCH else [])
GK = set(D["netExclude"])

def ref(key, gk_in):
    C = D["combos"][key]; E = {}
    for e in C["coinc"]["pairs"]:
        E[frozenset((e["i"], e["j"]))] = [e["o"], 0]
    for L, s in (("pos", 1), ("neg", -1)):
        for e in C["pooled"][L]:
            E.setdefault(frozenset((e["i"], e["j"])), [e["overlap"], 0])[1] += s * e["w"]
    pl = sorted(n["d"] for n in C["pooled"]["nodes"] if n["secs"] > 0 and (gk_in or n["d"] not in GK))
    def score(c):
        tot = ot = 0
        for a, b in itertools.combinations(c, 2):
            o, w = E.get(frozenset((a, b)), [0, 0]); tot += w * 2400 / (o + 1200); ot += o
        return tot, ot
    cands = [c for c in itertools.combinations(pl, 5 if gk_in else 4) if not gk_in or GK & set(c)]
    best = max(cands, key=lambda c: (round(score(c)[0], 9), score(c)[1]))
    return sorted(best), score(best)[0]

fails = 0
def check(ok, msg):
    global fails
    print(("OK   " if ok else "FAIL ") + msg); fails += not ok

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 950}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("file://" + HTML); pg.fill("#pw", PW); pg.click("#go"); pg.wait_for_timeout(3500)
    for key in D["combos"]:
        pg.click("#jNone")
        for j in key.split("+"):
            pg.click(f'#jChips .chip[data-j="{j}"]')
        for gk in (True, False):
            if pg.is_checked("#sgGK") != gk:
                pg.click("#sgGK")
            pg.wait_for_timeout(250)
            got = pg.evaluate("window.__sgBest")
            exp, sc = ref(key, gk)
            check(got and sorted(got["players"]) == exp and abs(got["score"] - sc) < 1e-6 and got["key"] == key,
                  f"{key} gk={gk}: {exp} score {sc:.3f}")
            if gk:
                check(got["keeper"] in GK and sum(d in GK for d in got["players"]) >= 1, f"{key}: at least one goalkeeper, keeper marked")
            else:
                check(not GK & set(got["players"]) and len(got["players"]) == 4, f"{key}: 4 outfield, no goalkeeper")
            txt = pg.inner_text("#sgBest")
            check(all(f"#{d}" in txt for d in exp), f"{key} gk={gk}: lineup shown under the goal tables")
    norot = [j["id"] for j in D["allJ"] if not j["hasRot"]]
    if norot:
        pg.click("#jNone"); pg.click(f'#jChips .chip[data-j="{norot[0]}"]'); pg.wait_for_timeout(250)
        check(pg.inner_text("#sgBest").strip() == "", f"{norot[0]} only (no rotation data): no lineup")
    for lang in ("ca", "es", "en"):
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(200)
    check(not pg.evaluate("Object.keys(window.__missing||{})"), "no missing translations")
    check(not errs, f"no page errors {errs}")
    b.close()
print("All OK" if not fails else f"{fails} FAIL"); sys.exit(1 if fails else 0)
