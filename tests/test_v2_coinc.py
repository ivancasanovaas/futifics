"""Playwright test of section 4: on-court coincidence network against the segment-level null model.

- the disparity filter (α*, presets, table, texts) is gone;
- link classes (above / below / consistent) = BH computed here in Python over
  combos[key].coinc, with and without goalkeepers, for J4, J8 and J4+J8 and several q;
- views, q presets, "ratio" width; free drag (no box), pan and zoom;
- goalkeeper switch, statistics panel and its updates; notice with J2 only; 390 px.

Usage: UFSM_EXCEL=... UFSM_FOTOS=... UFSM_LOGO=... UFSM_PASSWORD=... python3 tests/test_v2_coinc.py (skips when any is missing)
"""
import json
import os
import statistics
import subprocess
import sys

import _env

PW = _env.skip_script()

from playwright.sync_api import sync_playwright

OUT, DATOS = "/tmp/v4.html", "/tmp/v4.json"
SHOT = os.path.join(_env.TMP, "futifics_t4.png")
_env.generate(OUT, DATOS)
D = json.load(open(DATOS))
GK = set(D["netExclude"])
fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


def bh(ps):
    """Benjamini-Hochberg q-values (independent of the page)."""
    m = len(ps)
    order = sorted(range(m), key=lambda k: ps[k])
    q = [0.0] * m
    run = 1.0
    for rank in range(m, 0, -1):
        k = order[rank - 1]
        run = min(run, ps[k] * m / rank)
        q[k] = min(1.0, run)
    return q


def expected(key, gk, q):
    """{(i, j): class} for the testable pairs (sd > 0) among the nodes shown."""
    c = D["combos"][key]["coinc"]
    nodes = {d for d in c["players"] if gk or d not in GK}
    fam = [p for p in c["pairs"] if p["i"] in nodes and p["j"] in nodes and p["sd"] > 0]
    qs = bh([p["p"] for p in fam])
    out = {}
    for p, qv in zip(fam, qs):
        sig = qv <= q
        out[(p["i"], p["j"])] = ("above" if p["z"] > 0 else "below") if sig and p["z"] != 0 else "cons"
    return out, qs, nodes


def select(pg, ids):
    pg.click("#jNone")
    for j in ids:
        pg.click(f'#jChips .chip[data-j="{j}"]')
    pg.wait_for_timeout(250)


def dbg(pg):
    return pg.evaluate("() => { const d = window.__coincDebug; return JSON.parse(JSON.stringify({...d, bh: undefined})); }")


def set_q(pg, txt):
    pg.fill("#cnQ", txt); pg.dispatch_event("#cnQ", "change"); pg.wait_for_timeout(150)


def set_gk(pg, on):
    if pg.is_checked("#cnGK") != on:
        pg.click("#cnGK"); pg.wait_for_timeout(200)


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

    # ---------- the disparity filter is gone ----------
    gone = ["#alpha", "#alphaNum", "#alphaPre", "#aOpt", "#etable", "#dInput", "#wMode", "#thr", "#netStat"]
    check(all(pg.locator(s).count() == 0 for s in gone), "sin controles del disparity filter")
    old_keys = ["alphaLbl", "aOptBtn", "aOptT", "stat3opt", "formula", "formula2", "etLead", "vBB", "lgBB", "eDisp", "dLbl", "normNote", "wNorm"]
    left = pg.evaluate(f"{json.dumps(old_keys)}.filter(k => ['ca','es','en'].some(l => k in I18N[l]))")
    check(left == [], f"sin claves del disparity filter: {left}")
    check(pg.evaluate("typeof window.__debug") == "undefined", "window.__debug ya no existe")
    for lang in ("ca", "es", "en"):
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(250)
        tx = pg.inner_text("#s-net").lower()
        check(not any(w in tx for w in ("disparity", "α*", "serrano", "backbone")), f"[{lang}] el apartado 4 no menciona el disparity filter")
    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(250)

    # ---------- defaults ----------
    select(pg, ["J4", "J8"])
    d = dbg(pg)
    check(d["key"] == "J4+J8" and abs(d["q"] - 0.05) < 1e-12 and d["gk"] is False and d["view"] == "all" and d["width"] == "o",
          f"por defecto: J4+J8, q = 0,05, sin porteros, vista todas, ancho ∝ o ({d['key']}, {d['q']}, {d['gk']}, {d['view']}, {d['width']})")
    check(pg.input_value("#cnQ") == "0,05" and not pg.is_checked("#cnGK"), "caja q = 0,05 y porteros desmarcados")
    check(not (set(d["nodes"]) & GK), "sin porteros por defecto")
    check(pg.locator("#net .node image").count() > 0 and pg.locator("#net .node").count() == len(d["nodes"]), "nodos con foto")

    # ---------- browser BH = Python BH ----------
    for key, ids in (("J4", ["J4"]), ("J8", ["J8"]), ("J4+J8", ["J4", "J8"])):
        select(pg, ids)
        for gk in (False, True):
            set_gk(pg, gk)
            for q, qtxt in ((0.05, "0,05"), (0.1, "0,1"), (0.5, "0,5"), (0.9, "0,9")):
                set_q(pg, qtxt)
                d = dbg(pg)
                want, qs, nodes = expected(key, gk, q)
                got = {(i, j): c for i, j, c, _ in d["shown"]}
                gotq = {(i, j): qv for i, j, _, qv in d["shown"]}
                wq = dict(zip(want, qs))
                okq = set(gotq) == set(wq) and all(abs(gotq[k] - wq[k]) < 1e-9 for k in wq)
                check(d["key"] == key and d["gk"] is gk and abs(d["q"] - q) < 1e-12 and got == want and okq and set(d["nodes"]) == nodes,
                      f"{key} porteros={gk} q={q}: clases = BH Python ({sum(c != 'cons' for c in want.values())} significativos de {len(want)})")
                st = d["stats"]
                cnt = lambda c: sum(1 for v in want.values() if v == c)
                check((st["above"], st["below"], st["cons"]) == (cnt("above"), cnt("below"), cnt("cons")) and st["nodes"] == len(nodes),
                      f"{key} porteros={gk} q={q}: panel {st['above']}/{st['below']}/{st['cons']}, {st['nodes']} nodos")
    set_gk(pg, False); set_q(pg, "0,05")

    # BH with non-trivial values
    r = pg.evaluate("window.__coincDebug.bh([0.001, 0.04, 0.03, 0.2, 0.012, 0.5, 0.049])")
    want = bh([0.001, 0.04, 0.03, 0.2, 0.012, 0.5, 0.049])
    check(all(abs(a - b) < 1e-12 for a, b in zip(r, want)), f"bh() del navegador = BH de Python {r}")

    # ---------- colours and views ----------
    select(pg, ["J4", "J8"]); set_q(pg, "0,9")
    d = dbg(pg)
    sig = [s for s in d["shown"] if s[2] != "cons"]
    check(any(s[2] == "above" for s in sig) and any(s[2] == "below" for s in sig), f"q = 0,9: hay enlaces por encima y por debajo ({len(sig)})")
    cols = pg.eval_on_selector_all("#net line.cn-e", "ls => ls.map(l => [l.dataset.k, l.dataset.c, l.getAttribute('stroke')])")
    colmap = {}
    for k, c, s in cols:
        colmap.setdefault(c, set()).add(s)
    check(len(colmap.get("above", set())) == 1 and len(colmap.get("below", set())) == 1 and colmap["above"] != colmap["below"]
          and colmap.get("cons") and not (colmap["cons"] & (colmap["above"] | colmap["below"])), f"un color por clase: {colmap}")
    n_all = d["stats"]["edges"]
    pg.click('#cnView button[data-v="sig"]'); pg.wait_for_timeout(150)
    d2 = dbg(pg)
    drawn = pg.eval_on_selector_all("#net line.cn-e", "ls => ls.map(l => l.dataset.c)")
    check(d2["view"] == "sig" and drawn and all(c != "cons" for c in drawn) and d2["stats"]["edges"] == len(sig),
          f"vista «significatius»: solo {len(sig)} enlaces significativos")
    pg.click('#cnView button[data-v="cmp"]'); pg.wait_for_timeout(150)
    bg = pg.locator("#net line.cn-bg").count(); fg = pg.locator("#net line.cn-e").count()
    check(bg == n_all and fg == len(sig), f"vista «compara»: {bg} de fondo + {fg} significativos")
    pg.click('#cnView button[data-v="all"]'); pg.wait_for_timeout(150)
    w_o = pg.eval_on_selector_all("#net line.cn-e", "ls => ls.map(l => +l.getAttribute('stroke-width'))")
    pg.click('#cnWidth button[data-w="ratio"]'); pg.wait_for_timeout(150)
    w_r = pg.eval_on_selector_all("#net line.cn-e", "ls => ls.map(l => +l.getAttribute('stroke-width'))")
    check(dbg(pg)["width"] == "ratio" and w_o != w_r and "o/E" in pg.inner_text("#cnLegend"), "modo proporción: cambia el grosor y la leyenda dice o/E")
    pg.click('#cnWidth button[data-w="o"]'); pg.wait_for_timeout(150)

    # q presets
    for qq, lbl in ((0.01, "0,01"), (0.1, "0,1"), (0.05, "0,05")):
        pg.click(f'#cnQPre button[data-q="{qq}"]'); pg.wait_for_timeout(120)
        check(abs(dbg(pg)["q"] - qq) < 1e-12 and pg.input_value("#cnQ") == lbl
              and pg.locator(f'#cnQPre button[data-q="{qq}"].on').count() == 1, f"preajuste q = {lbl}")
    set_q(pg, "abc")
    check(abs(dbg(pg)["q"] - 0.05) < 1e-12, "q no válida: se ignora")

    # link and node tooltips
    pg.locator("#s-net").scroll_into_view_if_needed()
    pg.evaluate("""() => { const l = document.querySelector('#net line.cn-e'), r = l.getBoundingClientRect();
        l.dispatchEvent(new MouseEvent('mousemove', {clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, bubbles: true})); }""")
    tt = pg.inner_text("#tip")
    check(all(s in tt for s in ("o =", "E =", "o/E", "z =", "p =", "q =")), f"tooltip de enlace completo: {tt!r}")
    pg.evaluate("""() => { const n = document.querySelector('#net .node'), r = n.getBoundingClientRect();
        n.dispatchEvent(new MouseEvent('mousemove', {clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, bubbles: true})); }""")
    tt = pg.inner_text("#tip")
    check("min" in tt and "#" in tt, f"tooltip de nodo: {tt!r}")
    pg.mouse.move(5, 5)

    # ---------- statistics panel ----------
    select(pg, ["J4", "J8"])
    d = dbg(pg); st = d["stats"]
    c = D["combos"]["J4+J8"]["coinc"]
    nodes = set(d["nodes"])
    os_ = [x["o"] for x in c["pairs"] if x["i"] in nodes and x["j"] in nodes and x["o"] > 0]
    check(st["edges"] == len(os_) and st["total"] == sum(os_) and abs(st["mean"] - sum(os_) / len(os_)) < 1e-9
          and abs(st["median"] - statistics.median(os_)) < 1e-9, f"panel: {st['edges']} enlaces, Σo {st['total']} s, media y mediana")
    check(st["R"] == c["R"] and st["segments"] == c["segments"] and st["jornadas"] == ["J4", "J8"], f"panel: R, tramos y jornadas {st['R']} {st['segments']} {st['jornadas']}")
    check(st["segmentsJS"] == c["segments"], f"los tramos que cuenta la web ({st['segmentsJS']}) = los del modelo en Python ({c['segments']})")
    panel = pg.inner_text("#cnStats")
    fam = [x for x in c["pairs"] if x["i"] in nodes and x["j"] in nodes and x["sd"] > 0]
    top_up = sorted([x for x in fam if x["z"] > 0], key=lambda x: -x["z"])[:3]
    top_dn = sorted([x for x in fam if x["z"] < 0], key=lambda x: x["z"])[:3]
    up = pg.eval_on_selector_all("#cnTopUp li", "ls => ls.map(l => l.dataset.k)")
    dn = pg.eval_on_selector_all("#cnTopDown li", "ls => ls.map(l => l.dataset.k)")
    check(up == [f"{x['i']}-{x['j']}" for x in top_up] and dn == [f"{x['i']}-{x['j']}" for x in top_dn], f"top 3 por z en cada sentido {up} {dn}")
    check(all(s in panel for s in ("J4", "J8", str(c["segments"]))) and "20" in panel, "el panel nombra jornadas, tramos y R")
    p48 = panel
    select(pg, ["J4"])
    check(pg.inner_text("#cnStats") != p48 and dbg(pg)["stats"]["segments"] == D["combos"]["J4"]["coinc"]["segments"], "el panel cambia con la cabecera")
    select(pg, ["J4", "J8"])
    before = dbg(pg)["stats"]; ptxt = pg.inner_text("#cnStats")
    set_gk(pg, True)
    after = dbg(pg)
    check(GK <= set(after["nodes"]) and after["stats"]["nodes"] == before["nodes"] + 2 and after["stats"]["edges"] > before["edges"]
          and pg.inner_text("#cnStats") != ptxt, f"porteros: +2 nodos ({before['nodes']} → {after['stats']['nodes']}) y más enlaces")
    check(pg.locator("#net .node").count() == len(after["nodes"]), "porteros: nodos dibujados")
    set_gk(pg, False)
    check(not (GK & set(dbg(pg)["nodes"])), "porteros: se vuelven a quitar")
    ptxt = pg.inner_text("#cnStats")
    set_q(pg, "0,9")
    check(pg.inner_text("#cnStats") != ptxt, "el panel cambia con q")
    pg.click('#cnView button[data-v="sig"]'); pg.wait_for_timeout(120)
    check(dbg(pg)["stats"]["edges"] != before["edges"], "el panel cambia con la vista")
    pg.click('#cnView button[data-v="all"]'); set_q(pg, "0,05")

    # player filter: "selected only" = BH over the pairs of the nodes shown
    pg.click("#pChips .chip >> nth=1"); pg.click("#pChips .chip >> nth=2"); pg.click("#pChips .chip >> nth=3"); pg.wait_for_timeout(150)
    hl = dbg(pg)
    pg.click('#netMode button[data-m="only"]'); pg.wait_for_timeout(200)
    on = dbg(pg)
    sel = set(pg.evaluate("[...document.querySelectorAll('#pChips .chip.on b')].map(b => +b.innerText)")) - GK
    nodes_gk = {d for d in c["players"] if d not in GK}
    m = len([x for x in c["pairs"] if x["i"] in nodes_gk and x["j"] in nodes_gk and x["sd"] > 0])
    mS = len([x for x in on["shown"]])
    check(len(hl["nodes"]) > len(on["nodes"]) and set(on["nodes"]) == sel and on["famSize"] == hl["famSize"] == m and mS < m,
          f"Only selected: {len(on['nodes'])} nodes drawn, family unchanged ({m} pairs)")
    # I1: the classes do not depend on the player filter (J8, players 7 and 14)
    select(pg, ["J8"]); pg.click("#pAll"); pg.wait_for_timeout(150)
    pg.click('#netMode button[data-m="hl"]'); pg.wait_for_timeout(150)
    for d in (7, 14):
        pg.click(f'#pChips .chip:has(b:text-is("{d}"))')
    pg.wait_for_timeout(150)
    off = dbg(pg)
    pg.click('#netMode button[data-m="only"]'); pg.wait_for_timeout(200)
    on2 = dbg(pg)
    cl = lambda d_: {(a, b): (c_, q_) for a, b, c_, q_ in d_["shown"]}
    check(on2["famSize"] == off["famSize"] and on2["stats"]["m"] == off["stats"]["m"] > 1 and set(on2["nodes"]) == {7, 14}
          and cl(on2) == {k: v for k, v in cl(off).items() if k == (7, 14)} and cl(on2).get((7, 14), (None,))[0] == cl(off)[(7, 14)][0]
          and (on2["stats"]["above"], on2["stats"]["below"]) == (off["stats"]["above"], off["stats"]["below"]),
          f"Only selected: classes and family size ({off['famSize']}) identical on/off for J8 players 7 and 14")
    pg.click('#netMode button[data-m="hl"]'); pg.click("#pAll"); select(pg, ["J4", "J8"]); pg.wait_for_timeout(200)

    # ---------- model text ----------
    for lang, words in (("ca", ["tram", "porter", "J4", "168", "Benjamini", "dues cues"]),
                        ("es", ["tramo", "portero", "J4", "168", "Benjamini", "dos colas"]),
                        ("en", ["segment", "goalkeeper", "J4", "168", "Benjamini", "two-sided"])):
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(250)
        tx = pg.inner_text("#s-net")
        check(all(w in tx for w in words) and ("20 000" in tx or "20.000" in tx or "20,000" in tx), f"[{lang}] el texto explica el modelo")
        check(pg.input_value("#cnQ") == ("0.05" if lang == "en" else "0,05"), f"[{lang}] caja q con el separador decimal del idioma")
    check(pg.evaluate("[...window.__missing]") == [], f"sin claves sin traducción: {pg.evaluate('[...window.__missing]')}")
    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(250)

    # ---------- mm:ss without "x:60", smallest q, notice with no significant pair, tint by sign, o = 0 legend ----------
    import re
    TIPS = """() => [...document.querySelectorAll('#net line.cn-e, #net .node')].map(x => {
        const r = x.getBoundingClientRect();
        x.dispatchEvent(new MouseEvent('mousemove', {clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, bubbles: true}));
        return document.getElementById('tip').innerText; }).join('\\n')"""
    for key, ids in (("J4", ["J4"]), ("J8", ["J8"]), ("J4+J8", ["J4", "J8"])):
        select(pg, ids)
        for gk in (False, True):
            set_gk(pg, gk)
            txt = pg.inner_text("#cnStats") + pg.evaluate(TIPS)
            check(not re.search(r"\d:60", txt), f"{key} porteros={gk}: ningún «x:60» en panel ni tooltips")
    set_gk(pg, False); pg.mouse.move(5, 5)
    select(pg, ["J4", "J8"]); set_q(pg, "0,05")
    d = dbg(pg); st = d["stats"]
    want, qs, _ = expected("J4+J8", False, 0.05)
    check(abs(st["minQ"] - min(qs)) < 1e-12 and f"{min(qs):.2f}".replace(".", ",") in pg.inner_text("#cnStats"), f"panel: q ajustado mínimo {st['minQ']:.3f}")
    ns = "Cap parella supera la correcció BH amb q = 0,05"
    check(ns in pg.inner_text("#cnNoSigP") and ns in pg.inner_text("#cnNoSigL") and f"{len(want)} parelles" in pg.inner_text("#cnNoSigP"),
          f"sin significativos: aviso en el panel y la leyenda {pg.inner_text('#cnNoSigP')!r}")
    meth = pg.inner_text("#cnMethods")
    check(f"Amb {len(want)} parelles contrastades" in meth and "no que el model nul sigui cert" in meth, "métodos: frase sobre la potencia con los valores del momento")
    check("Completa les rotacions sense sortida" in meth, "métodos: la opción «Completa…» no afecta al apartado")
    cols = pg.eval_on_selector_all("#net line.cn-e", "ls => ls.map(l => [l.dataset.k, l.getAttribute('stroke')])")
    zmap = {f"{x['i']}-{x['j']}": x["z"] for x in D["combos"]["J4+J8"]["coinc"]["pairs"]}
    up = {c for k, c in cols if zmap[k] > 0}; dn = {c for k, c in cols if zmap[k] < 0}
    check(len(up) == 1 and len(dn) == 1 and up != dn and not (up | dn) & {"#e5484d", "#3d9be0"}, f"no significativas teñidas por el signo de z: {up} {dn}")
    check(pg.locator("#cnLgZero").count() == 0 and "no significativa" in pg.inner_text("#cnLegend"), "leyenda: dirección (no significativa) y sin entrada o = 0 si no hay")
    set_q(pg, "0,9")
    has0 = pg.evaluate("[...document.querySelectorAll('#net line.cn-e')].some(l => l.getAttribute('stroke-dasharray'))")
    check(has0 and "significativa sense cap coincidència" in pg.inner_text("#cnLgZero") and pg.locator("#cnNoSigP").count() == 0,
          "q = 0,9: entrada o = 0 en la leyenda y sin aviso de «cap parella»")
    for lang, w in (("es", "Ninguna pareja supera"), ("en", "No pair passes")):
        set_q(pg, "0,05" if lang == "es" else "0.05")
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(250)
        check(w in pg.inner_text("#cnNoSigP"), f"[{lang}] aviso sin significativos")
    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(250); set_q(pg, "0,05")

    # ---------- J2 only: notice ----------
    select(pg, ["J2"])
    check(pg.is_visible("#cnEmpty") and "J2" in pg.inner_text("#cnEmpty") and not pg.is_visible("#cnBody"), f"solo J2: aviso {pg.inner_text('#cnEmpty')!r}")
    select(pg, ["J2", "J4"])
    check(pg.is_visible("#cnBody") and "J2" in pg.inner_text("#cnNoRot") and dbg(pg)["key"] == "J4", "J2+J4: usa J4 y nombra J2")
    select(pg, [])
    check(pg.is_visible("#cnEmpty") and not pg.is_visible("#cnBody"), "sin jornadas: aviso")

    # ---------- free drag, pan and zoom ----------
    select(pg, ["J4", "J8"]); pg.wait_for_timeout(2500)
    pg.locator("#netwrap").scroll_into_view_if_needed()
    box = pg.locator("#net").bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    z0 = pg.evaluate("window.__coincDebug.zoom.k")
    pg.mouse.move(cx, cy)
    for _ in range(8):
        pg.mouse.wheel(0, 300); pg.wait_for_timeout(40)
    z1 = pg.evaluate("window.__coincDebug.zoom.k")
    check(z1 < z0, f"zoom con la rueda ({z0} → {z1:.2f})")
    d = dbg(pg)
    nd = d["nodes"][0]
    nb = pg.locator(f'#net .node[data-d="{nd}"]').bounding_box()
    sx, sy = nb["x"] + nb["width"] / 2, nb["y"] + nb["height"] / 2
    pg.mouse.move(sx, sy); pg.mouse.down()
    tx_, ty_ = box["x"] + box["width"] - 15, box["y"] + 20
    for k in range(1, 11):
        pg.mouse.move(sx + (tx_ - sx) * k / 10, sy + (ty_ - sy) * k / 10); pg.wait_for_timeout(20)
    pg.mouse.up()
    p1 = dbg(pg)["pos"][str(nd)]
    NW = d["NW"]
    check(p1[0] > NW + 400, f"nodo #{nd} arrastrado a x = {p1[0]:.0f}, más de 400 px fuera del ancho {NW:.0f}")
    pg.wait_for_timeout(2000)
    p2 = dbg(pg)["pos"][str(nd)]
    check(abs(p2[0] - p1[0]) < 1 and abs(p2[1] - p1[1]) < 1, f"la posición se mantiene ({p1} → {p2})")
    zz = pg.evaluate("({...window.__coincDebug.zoom})")
    pg.mouse.move(box["x"] + 8, box["y"] + box["height"] - 8); pg.mouse.down()
    pg.mouse.move(box["x"] + 108, box["y"] + box["height"] - 58, steps=5); pg.mouse.up()
    z2 = pg.evaluate("({...window.__coincDebug.zoom})")
    check(abs(z2["x"] - zz["x"] - 100) < 2 and abs(z2["y"] - zz["y"] + 50) < 2, f"desplazamiento arrastrando el fondo {zz} → {z2}")
    pg.click("#relayout"); pg.wait_for_timeout(2500)
    p3 = dbg(pg)["pos"][str(nd)]
    check(abs(p3[0] - p2[0]) > 1, "«Reordena» libera el nodo fijado")

    check(not errs, f"sin errores de consola: {errs}")

    # ---------- 1400 px screenshot: section 4 with J4+J8 ----------
    pg.click("#zReset"); pg.wait_for_timeout(300)
    hgt = pg.evaluate("document.documentElement.scrollHeight")
    pg.set_viewport_size({"width": 1400, "height": hgt}); pg.evaluate("scrollTo(0, 0)"); pg.wait_for_timeout(400)
    pg.click("#zReset"); pg.wait_for_timeout(300)
    r = pg.evaluate("(() => { const r = document.querySelector('#s-net').getBoundingClientRect(); return [r.x, r.y + scrollY, r.width, r.height]; })()")
    pg.screenshot(path=SHOT, clip={"x": r[0] - 8, "y": r[1] - 8, "width": r[2] + 16, "height": r[3] + 16})

    # ---------- 390 px ----------
    m = b.new_page(viewport={"width": 390, "height": 844})
    m.on("pageerror", lambda e: errs.append(str(e)))
    m.goto("file://" + OUT); m.fill("#pw", PW); m.click("#go"); m.wait_for_timeout(3000)
    m.locator("#s-net").scroll_into_view_if_needed(); m.wait_for_timeout(300)
    sw = m.evaluate("document.documentElement.scrollWidth")
    check(sw <= 390, f"390 px: sin desbordamiento horizontal ({sw})")
    a = m.locator("#cnStats").bounding_box(); n = m.locator("#netwrap").bounding_box()
    check(a["y"] >= n["y"] + n["height"] - 1 and a["width"] <= 390, f"390 px: panel debajo de la red ({a['y']:.0f} ≥ {n['y'] + n['height']:.0f})")
    sv = m.locator("#net").bounding_box(); cb = m.locator("#netwrap .netcorner").bounding_box()
    check(sv["y"] + sv["height"] <= cb["y"] + 1, f"390 px: botones en su franja, debajo del dibujo ({sv['y'] + sv['height']:.0f} ≤ {cb['y']:.0f})")
    check(not errs, f"390 px sin errores: {errs}")
    b.close()

print("\nTODO OK" if not fails else f"\n{len(fails)} FALLO(S)")
sys.exit(1 if fails else 0)
