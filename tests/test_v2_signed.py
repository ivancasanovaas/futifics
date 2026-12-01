"""Playwright test of section 5: goals for and against network pooled over the header selection, and net network.

Everything is compared with the clear-text data written by the generator with --datos, recomputed here without
going through the page:
- J4, J8, J4+J8: the layers come from combos[key].pooled and there is no jornada switch of its own;
- "For | Against" view: k, α (filtered / compare), width ∝ w with the same scale, shared positions;
- "Net" view: edge = w⁺ − w⁻ over the union of pairs, per 40 min = (w⁺ − w⁻)·2400/o, zero edges hidden by
  default (and dashed grey on request), o = 0 → "—" and no edge;
- node value: GF / GA on court (non-ambiguous goals of signed[j].goals, summed) and +/-, raw or per 40 min played;
  area ∝ |value| (ratio of radii = √ of the ratio of values), value 0 → minimum radius and grey; < 1200 s hatched
  in the per-40 views;
- tables: one <details> per selected jornada (J2 included, "On court" = "—"), the most recent open, columns
  Half, Clock, Score, Goal, Assist, On court, no entry or exit marks;
- goalkeeper switch (on by default), statistics panel in both views, J2 only, 390 px;
- Excel variant: empty goals-against layer in J8 and an ambiguous goal in J4 (reason in the table, outside the network).

Usage: UFSM_EXCEL=... UFSM_FOTOS=... UFSM_LOGO=... UFSM_PASSWORD=... python3 tests/test_v2_signed.py (skips when any is missing)
"""
import datetime
import json
import math
import os
import shutil
import subprocess
import sys

import _env

PW = _env.skip_script()

import openpyxl
from playwright.sync_api import sync_playwright

OUT, DATOS = "/tmp/v5.html", "/tmp/v5.json"
VAR_OUT, VAR_DATOS = "/tmp/v5_var.html", "/tmp/v5_var.json"
SHOT_A = os.path.join(_env.TMP, "futifics_t5a.png")
SHOT_B = os.path.join(_env.TMP, "futifics_t5b.png")


def generate(xlsx, out, datos):
    return _env.generate(out, datos, excel=xlsx)


D = generate(_env.EXCEL, OUT, DATOS)
GK = set(D["netExclude"])
LOW = 1200
fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


# ---------- independent reference ----------
def ref(key, gk=True):
    ids = key.split("+")
    P = D["combos"][key]["pooled"]
    secs = {n["d"]: n["secs"] for n in P["nodes"] if gk or n["d"] not in GK}
    gf = {d: 0 for d in secs}; ga = {d: 0 for d in secs}
    team = [0, 0]
    for j in ids:
        for g in D["signed"][j]["goals"]:
            team[g["tipo"] != "favor"] += 1
            if g["ambiguous"]:
                continue
            for d in g["onCourt"]:
                if d in secs:
                    (gf if g["tipo"] == "favor" else ga)[d] += 1
    lay = {l: {(e["i"], e["j"]): e for e in P[l] if e["i"] in secs and e["j"] in secs} for l in ("pos", "neg")}
    net = {}
    for k in set(lay["pos"]) | set(lay["neg"]):
        wp = lay["pos"].get(k, {}).get("w", 0); wn = lay["neg"].get(k, {}).get("w", 0)
        o = (lay["pos"].get(k) or lay["neg"].get(k))["overlap"]
        net[k] = (wp - wn, (wp - wn) * 2400 / o if o else None, o)
    return dict(P=P, secs=secs, gf=gf, ga=ga, lay=lay, net=net, team=team[0] - team[1])


def select(pg, ids):
    pg.click("#jNone")
    for j in ids:
        pg.click(f'#jChips .chip[data-j="{j}"]')
    pg.wait_for_timeout(250)


def dbg(pg):
    return pg.evaluate("JSON.parse(JSON.stringify(window.__signedDebug))")


def set_gk(pg, on):
    if pg.is_checked("#sgGK") != on:
        pg.click("#sgGK"); pg.wait_for_timeout(150)


def mode(pg, m):
    pg.click(f"#sgMode button[data-m='{m}']"); pg.wait_for_timeout(150)


def norm(pg, n):
    pg.click(f"#sgNorm button[data-n='{n}']"); pg.wait_for_timeout(150)


def set_alpha(pg, a):
    pg.fill("#sgAlpha", str(a)); pg.dispatch_event("#sgAlpha", "input"); pg.wait_for_timeout(100)


def set_k(pg, k):
    pg.fill("#sgK", str(k)); pg.dispatch_event("#sgK", "input"); pg.wait_for_timeout(100)


def nodes_of(pg, panel):
    """{shirt number: (radius, sign, hatched)} of the nodes drawn in a panel."""
    return {int(d): (r, s, h) for d, r, s, h in pg.evaluate(f"""[...document.querySelectorAll('{panel} g.sg-node')]
        .map(g => [g.dataset.d, +g.dataset.r, g.dataset.sign, g.classList.contains('lowexp')])""")}


def close(a, b, tol=1e-6):
    return a is not None and b is not None and abs(a - b) <= tol * max(1, abs(b))


def check_radii(nodes, vals, label, excl=()):
    """Area ∝ |value|: for two nodes above the minimum radius, r1/r2 = √(|v1|/|v2|); value 0 → minimum radius, grey.
    excl: nodes with few minutes in the per-40 views, outside the scale and capped at the maximum radius."""
    rmin = min(r for r, _, _ in nodes.values())
    big = sorted([d for d in nodes if vals[d] != 0 and nodes[d][0] > rmin + 1e-6 and d not in excl], key=lambda d: -abs(vals[d]))
    if excl:
        check(all(nodes[d][0] <= 32 + 1e-6 for d in excl), f"{label}: nodos con pocos minutos topados al radio máximo")
    if len(big) >= 2:
        a, b2 = big[0], big[-1]
        want = math.sqrt(abs(vals[a]) / abs(vals[b2]))
        check(abs(nodes[a][0] / nodes[b2][0] - want) < 1e-3, f"{label}: r#{a}/r#{b2} = {nodes[a][0] / nodes[b2][0]:.4f} ≈ √(|{vals[a]:.3g}|/|{vals[b2]:.3g}|) = {want:.4f}")
    elif not excl:
        check(False, f"{label}: hacen falta dos nodos por encima del radio mínimo")
    else:
        print(f"--   {label}: menos de dos nodos con ≥ 20 min fuera del radio mínimo, sin razón de radios que comprobar")
    zeros = [d for d in nodes if vals[d] == 0]
    if zeros:
        check(all(abs(nodes[d][0] - rmin) < 1e-6 and nodes[d][1] == "zero" for d in zeros), f"{label}: valor 0 → radio mínimo y gris ({zeros})")
    signs = {d: ("pos" if vals[d] > 0 else "neg" if vals[d] < 0 else "zero") for d in nodes}
    return zeros, signs


with sync_playwright() as p:
    b = p.chromium.launch()
    errs = []
    pg = b.new_page(viewport={"width": 1400, "height": 950})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto("file://" + OUT)
    pg.evaluate("localStorage.clear()")
    pg.reload()
    pg.fill("#pw", PW); pg.click("#go"); pg.wait_for_timeout(3000)
    check(pg.is_visible("#app"), "la web se desbloquea")

    # ---------- no jornada switch of its own; defaults ----------
    check(pg.locator("#sgJ").count() == 0, "ya no hay conmutador de jornada en el apartado 5")
    check(pg.locator("#s-signed .sg-p.out, #s-signed .sg-p.in").count() == 0, "sin marcas de entrada/salida")
    left = pg.evaluate("['sgJAria','sgSubNote','sgThIn'].filter(k => ['ca','es','en'].some(l => k in I18N[l]))")
    check(left == [], f"sin claves del conmutador ni de las marcas: {left}")
    select(pg, ["J4", "J8"])
    d = dbg(pg)
    check(d["key"] == "J4+J8" and d["view"] == "fa" and d["norm"] == "raw" and d["gk"] is True and d["k"] == 1 and abs(d["alpha"] - 0.05) < 1e-12,
          f"por defecto: J4+J8, a favor | en contra, bruto, porteros incluidos, k = 1, α = 0,05 ({d['key']}, {d['view']}, {d['norm']}, {d['gk']})")
    check(pg.is_checked("#sgGK"), "casilla de porteros marcada por defecto")

    # ---------- for | against: pooled layers, k, α ----------
    for key, ids in (("J4", ["J4"]), ("J8", ["J8"]), ("J4+J8", ["J4", "J8"])):
        select(pg, ids)
        for gk in (True, False):
            set_gk(pg, gk)
            R = ref(key, gk)
            d = dbg(pg)
            for layer, panel in (("pos", "#sgPos"), ("neg", "#sgNeg")):
                want = {f"{i}-{j}" for i, j in R["lay"][layer]}
                check(d["key"] == key and set(d[layer + "Shown"]) == want, f"{key} porteros={gk} {layer}: enlaces = pooled.{layer} ({len(want)})")
                drawn = pg.evaluate(f"[...document.querySelectorAll('{panel} line.sg-link')].map(l => [l.dataset.k, +l.dataset.w])")
                check(all(R["lay"][layer][tuple(map(int, k.split('-')))]["w"] == w for k, w in drawn), f"{key} porteros={gk} {layer}: pesos = pooled")
                nd = nodes_of(pg, panel)
                check(set(nd) == set(R["secs"]), f"{key} porteros={gk} {layer}: nodos {sorted(nd)}")
                vals = R["gf"] if layer == "pos" else R["ga"]
                check(d["nodeVals"] == {str(k): [R["gf"][k], R["ga"][k]] for k in R["secs"]}, f"{key} porteros={gk}: nodeVals = [GF, GA] en pista")
                check(all(nd[k][1] == ("zero" if vals[k] == 0 else layer) for k in nd), f"{key} porteros={gk} {layer}: color del nodo según el valor")
            # same area scale in both panels
            both = {**{("p", k): v for k, v in nodes_of(pg, "#sgPos").items()}, **{("n", k): v for k, v in nodes_of(pg, "#sgNeg").items()}}
            bv = {("p", k): R["gf"][k] for k in R["secs"]} | {("n", k): R["ga"][k] for k in R["secs"]}
            check_radii(both, bv, f"{key} porteros={gk} a favor|en contra (misma escala)")
            st = d["stats"]
            for layer in ("pos", "neg"):
                E = R["lay"][layer]
                ok = (st[layer]["N"] == R["P"]["N"][layer] and st[layer]["edges"] == len(E) and st[layer]["sumW"] == sum(e["w"] for e in E.values())
                      and st[layer]["retained"] == sum(e["p"] < 0.05 for e in E.values()))
                check(ok, f"{key} porteros={gk} {layer}: panel N {st[layer]['N']}, enlaces {st[layer]['edges']}, Σw {st[layer]['sumW']}, retenidos {st[layer]['retained']}")
            topv = lambda m: sorted(m.values(), reverse=True)[:3]
            check([v for _, v in st["topGF"]] == topv(R["gf"]) and [v for _, v in st["topGA"]] == topv(R["ga"]),
                  f"{key} porteros={gk}: top 3 GF {st['topGF']} y GA {st['topGA']}")
    set_gk(pg, True)
    select(pg, ["J4", "J8"])
    R = ref("J4+J8")
    for k in (2, 3):
        set_k(pg, k)
        d = dbg(pg)
        for layer in ("pos", "neg"):
            want = {f"{i}-{j}" for (i, j), e in R["lay"][layer].items() if e["w"] >= k}
            check(set(d[layer + "Shown"]) == want and d["stats"][layer]["edges"] == len(want), f"J4+J8 {layer}: k = {k} deja {len(want)} enlaces")
    set_k(pg, 1)
    pg.click("#sgView button[data-v='filt']"); pg.wait_for_timeout(100)
    for a in (1, 0.2, 0.05):
        set_alpha(pg, a)
        d = dbg(pg)
        for layer in ("pos", "neg"):
            want = {f"{i}-{j}" for (i, j), e in R["lay"][layer].items() if e["p"] < a}
            check(set(d[layer + "Shown"]) == want and d["stats"][layer]["retained"] == len(want), f"J4+J8 {layer}: α = {a} retiene {len(want)}")
    pg.click("#sgAPre button[data-a='0.1']"); pg.wait_for_timeout(100)
    pg.click("#sgView button[data-v='cmp']"); pg.wait_for_timeout(100)
    for layer, panel in (("pos", "#sgPos"), ("neg", "#sgNeg")):
        kept = pg.evaluate(f"[...document.querySelectorAll('{panel} line.sg-link.kept')].map(l => l.dataset.k)")
        check(set(dbg(pg)[layer + "Shown"]) == {f"{i}-{j}" for i, j in R["lay"][layer]} and set(kept) == {f"{i}-{j}" for (i, j), e in R["lay"][layer].items() if e["p"] < 0.1},
              f"J4+J8 {layer}: comparar = todos de fondo + retenidos con α = 0,1")
    pg.click("#sgView button[data-v='full']"); pg.click("#sgAPre button[data-a='0.05']"); pg.wait_for_timeout(100)
    ratios = pg.evaluate("[...document.querySelectorAll('#sgPos line.sg-link, #sgNeg line.sg-link')].map(l => +l.getAttribute('stroke-width') / +l.dataset.w)")
    check(max(ratios) - min(ratios) < 1e-6, "grosor ∝ w con la misma escala en los dos paneles")
    pos_xy = pg.evaluate("[...document.querySelectorAll('#sgPos g.sg-node')].map(g => g.dataset.d + '@' + g.getAttribute('transform'))")
    neg_xy = pg.evaluate("[...document.querySelectorAll('#sgNeg g.sg-node')].map(g => g.dataset.d + '@' + g.getAttribute('transform'))")
    check(pos_xy == neg_xy and [int(s.split("@")[0]) for s in pos_xy] == sorted(int(s.split("@")[0]) for s in pos_xy),
          "mismas posiciones en los dos paneles, en círculo por dorsal")
    check(pg.locator("#sgPos g.sg-node image").count() > 0, "nodos con foto")
    check(pg.locator("#sgPos g.sg-node.lowexp, #sgNeg g.sg-node.lowexp").count() == 0, "en bruto no se raya ningún nodo")

    # ---------- net network ----------
    mode(pg, "net")
    check(pg.is_visible("#sgNet") and not pg.is_visible("#sgPos") and not pg.is_visible("#sgNeg"), "vista neta: un solo panel")
    check(not pg.is_visible("#sgView") and pg.is_visible("#sgNorm"), "vista neta: normalización visible, vistas de capa ocultas")
    for key, ids in (("J4", ["J4"]), ("J8", ["J8"]), ("J4+J8", ["J4", "J8"])):
        select(pg, ids)
        for gk in (True, False):
            set_gk(pg, gk)
            R = ref(key, gk)
            for nm in ("raw", "p40"):
                norm(pg, nm)
                d = dbg(pg)
                idx = 0 if nm == "raw" else 1
                want = {k: v[idx] for k, v in R["net"].items() if v[idx] is not None and v[0] != 0}
                got = {(i, j): v for i, j, v in d["netShown"]}
                check(d["view"] == "net" and d["norm"] == nm and set(got) == set(want) and all(close(got[k], want[k]) for k in want),
                      f"{key} porteros={gk} {nm}: aristas = w⁺ − w⁻{' ·2400/o' if nm == 'p40' else ''}, sin las cero ({len(want)} de {len(R['net'])})")
                lines = pg.evaluate("[...document.querySelectorAll('#sgNet line.sg-link')].map(l => [l.dataset.k, l.dataset.sign, l.getAttribute('stroke')])")
                check(len(lines) == len(want) and all(s == ("pos" if want[tuple(map(int, k.split('-')))] > 0 else "neg") for k, s, _ in lines),
                      f"{key} porteros={gk} {nm}: color de la arista según el signo")
                pm = {k: R["gf"][k] - R["ga"][k] for k in R["secs"]}
                nv = pm if nm == "raw" else {k: pm[k] * 2400 / R["secs"][k] for k in R["secs"]}
                check(set(d["nodeVals"]) == {str(k) for k in nv} and all(close(d["nodeVals"][str(k)], v) for k, v in nv.items()),
                      f"{key} porteros={gk} {nm}: nodo = +/−{' por 40 min jugados' if nm == 'p40' else ''}")
                nd = nodes_of(pg, "#sgNet")
                lowN = {k for k, s_ in R["secs"].items() if s_ < LOW} if nm == "p40" else set()
                zeros, signs = check_radii(nd, nv, f"{key} porteros={gk} neta {nm}", lowN)
                ew = pg.evaluate("[...document.querySelectorAll('#sgNet line.sg-link:not(.sg-zero)')].map(l => [l.dataset.k, +l.getAttribute('stroke-width'), +l.dataset.o, l.classList.contains('lowexp'), l.getAttribute('stroke-dasharray')])")
                if ew:
                    top = max(ew, key=lambda x: x[1])
                    hi = [x for x in ew if x[2] >= LOW]
                    okw = all(x[1] <= (2 if x[3] else 10) + 1e-9 for x in ew) and all(x[3] == (nm == "p40" and x[2] < LOW) and (x[4] == "3 3") == x[3] for x in ew)
                    if nm == "p40" and hi:
                        okw = okw and top[2] >= LOW and abs(max(x[1] for x in hi) - 10) < 1e-6
                    check(okw, f"{key} porteros={gk} {nm}: escala de aristas con ≥ 20 min juntos, las demás discontinuas y topadas (más ancha: {top[0]}, o = {top[2]})")
                check(all(nd[k][1] == signs[k] for k in nd), f"{key} porteros={gk} {nm}: color del nodo = signo de +/−")
                low = {k for k, s in R["secs"].items() if s < LOW}
                hok = pg.evaluate("[...document.querySelectorAll('#sgNet g.sg-node.lowexp .hatch')].every(c => document.getElementById(c.getAttribute('fill').slice(5, -1)) instanceof SVGPatternElement)")
                check(hok, f"{key} porteros={gk} {nm}: el rayado apunta a un patrón que existe")
                check({k for k in nd if nd[k][2]} == (low if nm == "p40" else set()), f"{key} porteros={gk} {nm}: rayados {sorted(k for k in nd if nd[k][2])} (< 1200 s: {sorted(low)})")
                st = d["stats"]
                raw = [v[0] for v in R["net"].values()]
                check(st["sumPos"] == sum(v for v in raw if v > 0) and st["sumNeg"] == sum(v for v in raw if v < 0) and st["team"] == R["team"],
                      f"{key} porteros={gk} {nm}: Σ+ {st['sumPos']}, Σ− {st['sumNeg']}, +/− del equipo {st['team']}")
                r40 = [v[1] for v in R["net"].values() if v[1] is not None and v[2] >= LOW]
                okp = ([v for *_, v in st["best"]["raw"]] == sorted([v for v in raw if v > 0], reverse=True)[:3]
                       and [v for *_, v in st["worst"]["raw"]] == sorted([v for v in raw if v < 0])[:3]
                       and all(close(a, b2) for a, b2 in zip([v for *_, v in st["best"]["p40"]], sorted([v for v in r40 if v > 0], reverse=True)[:3]))
                       and len(st["best"]["p40"]) == len(sorted([v for v in r40 if v > 0])[:3])
                       and all(close(a, b2) for a, b2 in zip([v for *_, v in st["worst"]["p40"]], sorted([v for v in r40 if v < 0])[:3]))
                       and len(st["worst"]["p40"]) == len([v for v in r40 if v < 0][:3]))
                check(okp, f"{key} porteros={gk} {nm}: mejores/peores parejas en bruto y por 40 min")
                p40 = {k: pm[k] * 2400 / R["secs"][k] for k in R["secs"] if R["secs"][k] >= LOW}
                okt = (all(close(a, b2) for a, b2 in zip([v for _, v in st["top"]], sorted(p40.values(), reverse=True)[:3]))
                       and all(close(a, b2) for a, b2 in zip([v for _, v in st["bottom"]], sorted(p40.values())[:3]))
                       and sorted(st["few"]) == sorted(low))
                check(okt, f"{key} porteros={gk} {nm}: top/bottom +/− por 40 (≥ 20 min) y «pocos minutos» {st['few']}")
    # per 40 min, J4+J8: the widest edge has o ≥ 1200 and (10,19) is flagged as low exposure
    select(pg, ["J4", "J8"]); set_gk(pg, True); mode(pg, "net"); norm(pg, "p40")
    ew = pg.evaluate("[...document.querySelectorAll('#sgNet line.sg-link')].map(l => [l.dataset.k, +l.getAttribute('stroke-width'), +l.dataset.o, l.classList.contains('lowexp')])")
    top = max(ew, key=lambda x: x[1]); e1019 = next((x for x in ew if x[0] == "10-19"), None)
    check(top[2] >= LOW and e1019 is not None and e1019[3], f"J4+J8 por 40: más ancha {top[0]} (o = {top[2]}), 10-19 de poca exposición ({e1019})")
    check("20" in pg.inner_text("#sgLegend") and pg.locator("#sgLegend i[style*='dashed']").count() >= 1, "leyenda: discontinua = menos de 20 min juntos")
    tipe = pg.evaluate("""(() => { const l = document.querySelector('#sgNet line.sg-link[data-k="10-19"]'); l.dispatchEvent(new MouseEvent('mousemove', {clientX: 50, clientY: 50, bubbles: true}));
      const s = document.getElementById('tip').innerText; l.dispatchEvent(new MouseEvent('mouseleave')); return s; })()""")
    check("20" in tipe.split("\n")[-1], f"tooltip de la arista 10-19 avisa de los pocos minutos: {tipe!r}")
    norm(pg, "raw")
    tipr = pg.evaluate("""(() => { const l = document.querySelector('#sgNet line.sg-link[data-k="10-19"]'); l.dispatchEvent(new MouseEvent('mousemove', {clientX: 50, clientY: 50, bubbles: true}));
      const s = document.getElementById('tip').innerText; l.dispatchEvent(new MouseEvent('mouseleave')); return s; })()""")
    lowtxt = pg.evaluate("I18N.ca.sgTLowE")
    check(e1019[2] < LOW and lowtxt not in tipr and lowtxt in tipe, f"en brut, el tooltip de 10-19 (o = {e1019[2]}) no porta l'avís de pocs minuts")
    norm(pg, "p40")
    st = dbg(pg)["stats"]
    note = pg.locator("#sgNoNegNote").count() == 1
    check(note == any(v >= 0 for _, v in st["bottom"]), f"nota de «sin negativos» solo si hace falta ({st['bottom']})")
    check(pg.evaluate("I18N.ca.sgStSumNote") in pg.inner_text("#sgStats"), "panel: nota sobre las Σ (10 parejas por gol)")
    # zero edges: hidden by default, dashed and grey on request
    select(pg, ["J4", "J8"]); set_gk(pg, True); norm(pg, "raw")
    R = ref("J4+J8")
    nz = [k for k, v in R["net"].items() if v[0] == 0]
    check(len(nz) > 0 and pg.locator("#sgNet line.sg-zero").count() == 0, f"aristas cero ({len(nz)}) ocultas por defecto")
    pg.click("#sgZero"); pg.wait_for_timeout(150)
    z = pg.evaluate("[...document.querySelectorAll('#sgNet line.sg-zero')].map(l => [l.dataset.k, l.getAttribute('stroke-dasharray')])")
    check(len(z) == len(nz) and all(dsh for _, dsh in z) and {k for k, _ in z} == {f"{i}-{j}" for i, j in nz}, "con la opción, aristas cero discontinuas")
    pg.click("#sgZero"); pg.wait_for_timeout(150)
    # o = 0 → "—", no infinite edge
    r = pg.evaluate("""window.__sgNetEdges([{i: 2, j: 3, w: 2, overlap: 0}, {i: 2, j: 5, w: 1, overlap: 600}], [{i: 2, j: 5, w: 3, overlap: 600}, {i: 3, j: 5, w: 1, overlap: 1200}], 'p40')""")
    byk = {(e["i"], e["j"]): e for e in r}
    check(byk[(2, 3)]["val"] is None and byk[(2, 3)]["label"] == "—", f"o = 0 → valor nulo y «—» ({byk[(2, 3)]})")
    check(close(byk[(2, 5)]["val"], (1 - 3) * 2400 / 600) and close(byk[(3, 5)]["val"], -1 * 2400 / 1200), "por 40 min: (w⁺ − w⁻)·2400/o, capa ausente = 0")
    # legend: size = magnitude, colour = direction, why not strength; raw and per 40 never mixed
    lg = pg.inner_text("#sgLegend")
    norm(pg, "p40")
    lg40 = pg.inner_text("#sgLegend")
    check(lg != lg40 and "40" in lg40, "la leyenda dice qué normalización se muestra")
    check("4" in pg.inner_text("#sgSizeNote") and len(pg.inner_text("#sgSizeNote")) > 60, "texto sobre tamaño, color y fuerza de nodo")
    tipn = pg.evaluate("""(() => { const g = document.querySelector('#sgNet g.sg-node.lowexp'); g.dispatchEvent(new MouseEvent('mousemove', {clientX: 50, clientY: 50, bubbles: true}));
      const s = document.getElementById('tip').innerText; g.dispatchEvent(new MouseEvent('mouseleave')); return s; })()""")
    check("20" in tipn, f"tooltip de nodo con pocos minutos lo avisa: {tipn!r}")
    norm(pg, "raw")
    # player filter: dims and updates the panel
    pg.click("#pChips .chip >> nth=0"); pg.wait_for_timeout(200)
    d = dbg(pg)
    check(d["stats"].get("sel") and pg.locator("#sgNet g.sg-node.dim").count() > 0, "el filtro de jugadores atenúa nodos y añade su bloque al panel")
    pg.click("#pAll"); pg.wait_for_timeout(200)

    # ---------- 1400 px screenshots, J4+J8 ----------
    def shoot(path):
        hgt = pg.evaluate("document.documentElement.scrollHeight")
        pg.set_viewport_size({"width": 1400, "height": hgt}); pg.evaluate("scrollTo(0, 0)"); pg.wait_for_timeout(400)
        r = pg.evaluate("(() => { const r = document.querySelector('#s-signed').getBoundingClientRect(); return [r.x, r.y + scrollY, r.width, r.height]; })()")
        pg.screenshot(path=path, clip={"x": r[0] - 8, "y": r[1] - 8, "width": r[2] + 16, "height": r[3] + 16})
        pg.set_viewport_size({"width": 1400, "height": 950})
    select(pg, ["J4", "J8"])
    mode(pg, "fa"); shoot(SHOT_A)
    mode(pg, "net"); norm(pg, "p40"); shoot(SHOT_B)   # net network per 40 min: low-exposure edges dashed
    norm(pg, "raw"); mode(pg, "fa")

    # ---------- tables ----------
    select(pg, ["J2", "J4", "J8"])
    det = pg.evaluate("[...document.querySelectorAll('#sgGoals details')].map(d => [d.dataset.j, d.open])")
    check(det == [["J2", False], ["J4", False], ["J8", True]], f"un <details> por jornada, la más reciente abierta: {det}")
    check(pg.inner_text("#sgNoRot").count("J2") == 1, f"aviso con las jornadas sin rotaciones: {pg.inner_text('#sgNoRot')!r}")
    check(dbg(pg)["key"] == "J4+J8", "J2 no cambia la clave de la red")
    HEAD = {"ca": ["Part", "Cronòmetre", "Marcador", "Gol", "Assistència", "A pista"],
            "es": ["Parte", "Crono", "Marcador", "Gol", "Asistencia", "En pista"],
            "en": ["Half", "Clock", "Score", "Goal", "Assist", "On court"]}
    for lang in ("ca", "es", "en"):
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(250)
        hs = pg.evaluate("[...document.querySelectorAll('#sgGoals details')].map(d => [...d.querySelectorAll('thead th')].map(th => th.textContent.trim()))")
        check(len(hs) == 3 and all(h == HEAD[lang] for h in hs), f"[{lang}] columnas {hs[0] if hs else None}")
    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(250)
    rows = lambda j: pg.evaluate(f"""[...document.querySelectorAll('#sgGoals details[data-j="{j}"] tbody tr')].map(r => [...r.cells].map(c => c.textContent.trim()))""")
    j2 = rows("J2")
    g2 = sorted([g for g in D["goals"] if g["jornada"] == 2], key=lambda g: g["t"])
    check(len(j2) == len(g2) and all(r[5] == "—" for r in j2), f"J2: {len(g2)} files, «A pista» = «—»")
    check(all(r[1] == f"minut {g['minuto']}" and r[0] == "—" for r, g in zip(j2, g2)), f"J2: part «—» i minut ({j2[0][:2] if j2 else None})")
    check([r[2] for r in j2] == [f"{n}–?" for n in range(1, len(g2) + 1)], f"J2: marcador sense gols en contra registrats {[r[2] for r in j2]}")
    check(all(r[3].startswith(f"#{g['gol']} ") and (r[4] == "—" if g["asistencia"] is None else r[4].startswith(f"#{g['asistencia']} ")) for r, g in zip(j2, g2)), "J2: golejador i assistent")
    j4 = rows("J4")
    s4 = sorted(D["signed"]["J4"]["goals"], key=lambda g: g["t"])
    sc, want = [0, 0], []
    for g in s4:
        sc[g["tipo"] != "favor"] += 1; want.append(f"{sc[0]}–{sc[1]}")
    check([r[2] for r in j4] == want, f"J4: marcador {[r[2] for r in j4]}")
    oc = pg.evaluate("""[...document.querySelectorAll('#sgGoals details[data-j="J4"] tbody tr')].map(r => [...r.cells[5].querySelectorAll('.sg-p')].map(e => +e.dataset.d))""")
    check(all(sorted(a) == sorted(g["onCourt"]) for a, g in zip(oc, s4)), "J4: a pista = onCourt, sense marques")
    hl = pg.evaluate("[I18N.ca.h1s, I18N.ca.h2s]")
    check([r[:2] for r in j4] == [[hl[g["half"] - 1], f"{g['clock'] // 60}:{g['clock'] % 60:02d}"] for g in s4], f"J4: part i crono ({[r[:2] for r in j4]})")
    pg.click('#sgGoals details[data-j="J2"] > summary'); pg.wait_for_timeout(100)
    det = pg.evaluate("[...document.querySelectorAll('#sgGoals details')].map(d => d.open)")
    check(det == [True, False, True], f"els panells s'obren per separat: {det}")

    # ---------- J2 only: notice, no networks, table ----------
    select(pg, ["J2"])
    check(not pg.is_visible("#sgNets") and pg.is_visible("#sgEmpty") and "J2" in pg.inner_text("#sgEmpty"), f"solo J2: aviso y sin redes ({pg.inner_text('#sgEmpty')!r})")
    check(pg.evaluate("document.querySelectorAll('#sgGoals details').length") == 1 and pg.is_visible("#sgGoals details[data-j='J2']"), "solo J2: la tabla de J2 se ve")
    check(dbg(pg)["key"] is None, "solo J2: sin clave")
    pg.click("#jNone"); pg.wait_for_timeout(200)
    check(pg.is_visible("#sgEmpty") and pg.evaluate("document.querySelectorAll('#sgGoals details').length") == 0, "sin jornadas: aviso y sin tablas")
    pg.click("#jAll"); pg.wait_for_timeout(200)

    # ---------- languages ----------
    for lang in ("ca", "es", "en"):
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(250)
        for m in ("fa", "net"):
            mode(pg, m)
            check(len(pg.inner_text("#sgStats")) > 40 and len(pg.inner_text("#sgMethods")) > 300, f"[{lang}] {m}: panel y métodos con texto")
        check("2400" in pg.inner_text("#sgMethods") and "w⁺" in pg.inner_text("#sgMethods"), f"[{lang}] métodos con la red neta y las normalizaciones")
    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(250)
    check(pg.evaluate("[...window.__missing]") == [], f"sin claves sin traducción: {pg.evaluate('[...window.__missing]')}")
    check(not errs, f"sin errores de consola: {errs}")

    # ---------- 390 px ----------
    m = b.new_page(viewport={"width": 390, "height": 844})
    m.on("pageerror", lambda e: errs.append(str(e)))
    m.goto("file://" + OUT); m.fill("#pw", PW); m.click("#go"); m.wait_for_timeout(3000)
    for md in ("fa", "net"):
        m.click(f"#sgMode button[data-m='{md}']"); m.wait_for_timeout(200)
        m.locator("#s-signed").scroll_into_view_if_needed(); m.wait_for_timeout(200)
        sw = m.evaluate("document.documentElement.scrollWidth")
        check(sw <= 390, f"390 px {md}: sin desbordamiento horizontal ({sw})")
        st = m.locator("#sgStats").bounding_box()
        nets = m.locator("#sgPos" if md == "fa" else "#sgNet").bounding_box()
        check(st["y"] >= nets["y"] + nets["height"] - 1, f"390 px {md}: panel debajo de la red")
    m.click("#sgMode button[data-m='fa']"); m.wait_for_timeout(200)
    a1, a2 = m.locator("#sgPos").bounding_box(), m.locator("#sgNeg").bounding_box()
    check(a2["y"] >= a1["y"] + a1["height"] - 1, "390 px: paneles a favor y en contra apilados")
    check(not errs, f"390 px sin errores: {errs}")

    # ---------- variant: empty goals-against layer in J8, ambiguous goal in J4 ----------
    var_xlsx = "/tmp/v5_var.xlsx"
    shutil.copy(_env.EXCEL, var_xlsx)
    wb = openpyxl.load_workbook(var_xlsx)
    ws = wb["Gcontra"]
    for r in range(ws.max_row, 1, -1):
        if ws.cell(r, 1).value == 8:
            ws.delete_rows(r)
    ws.append([4, "2P", datetime.time(19, 0)])   # J4 2H 19:00 falls in the stretch with no data
    wb.save(var_xlsx)
    V = generate(var_xlsx, VAR_OUT, VAR_DATOS)
    check(V["signed"]["J8"]["N"]["neg"] == 0 and any(g["ambiguous"] == "gap" for g in V["signed"]["J4"]["goals"]), "variante preparada")
    v = b.new_page(viewport={"width": 1400, "height": 950})
    v.on("pageerror", lambda e: errs.append(str(e)))
    v.goto("file://" + VAR_OUT); v.fill("#pw", PW); v.click("#go"); v.wait_for_timeout(3000)
    select(v, ["J8"])
    check(dbg(v)["negShown"] == [] and v.is_visible("#sgNeg .sg-msg") and not v.is_visible("#sgNeg svg") and v.is_visible("#sgPos svg"),
          "variante J8: capa en contra vacía con texto en vez de red")
    select(v, ["J4"])
    amb = v.evaluate("""[...document.querySelectorAll('#sgGoals details[data-j="J4"] tbody tr.amb')].map(r => r.cells[5].innerText)""")
    check(len(amb) == 1 and len(amb[0]) > 10, f"variante J4: gol ambiguo con el motivo ({amb})")
    check(set(dbg(v)["negShown"]) == {f"{e['i']}-{e['j']}" for e in V["combos"]["J4"]["pooled"]["neg"]}, "el gol ambiguo no entra en la red")
    check(v.evaluate("[...window.__missing]") == [] and not errs, f"variante sin errores ni claves sin traducción: {errs}")
    b.close()

print("\nTODO OK" if not fails else f"\n{len(fails)} FALLO(S)")
sys.exit(1 if fails else 0)
