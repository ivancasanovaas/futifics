"""Playwright test of section 6: unified goals and assists network.

Everything is compared with the clear-text data written by the generator with --datos, recomputed here without
going through the page:
- no chips of its own: the header drives it; J1–J8 gives the same as the former "all" view (34 / 28 / 6 / 21);
- counts per selection (J1–J8, J4, J2 alone, J4+J8): goals, assisted, unassisted, connections, arrows, nodes;
- background: undirected edges = combos[key].pooled.pos of the selected jornadas with rotations; without them
  there is no background and a notice says so; a switch hides it;
- per-40 view: only jornadas with rotations (notice naming the excluded ones), node = (G + A)·2400/t_i,
  arrow = a_ij·2400/o_ij, o = 0 → "—", share a_ij/w⁺_ij in the tooltip, < 1200 s hatched / dashed;
- raw and per-40 labels differ; goalkeeper switch; statistics panel;
- detail, highlight, free drag (outside the box), 390 px, CA/ES/EN, no console errors.

Usage: UFSM_EXCEL=... UFSM_FOTOS=... UFSM_LOGO=... UFSM_PASSWORD=... python3 tests/test_v2_ga.py (skips when any is missing)
"""
import json
import os
import subprocess
import sys

import _env

PW = _env.skip_script()

from playwright.sync_api import sync_playwright

OUT, DATOS = "/tmp/v6.html", "/tmp/v6.json"
SHOT_A = os.path.join(_env.TMP, "futifics_t6a.png")
SHOT_B = os.path.join(_env.TMP, "futifics_t6b.png")
_env.generate(OUT, DATOS)
D = json.load(open(DATOS))
GK = set(D["netExclude"])
ROT = {j["id"] for j in D["jornadas"]}
ALL_IDS = [j["id"] for j in D["allJ"]]
LOW = 1200
fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


def close(a, b, tol=1e-6):
    return a is not None and b is not None and abs(a - b) < tol


# ---------- independent reference ----------
def ref(ids, view="raw", gk=True):
    rot = [j for j in ids if j in ROT]
    scope = ids if view == "raw" else rot
    nums = {int(j[1:]) for j in scope}
    recs = [r for r in D["ga"]["records"] if r["jornada"] in nums]
    solo = sum(1 for r in recs if not r["asistencia"])
    G, A, arrows = {}, {}, {}
    for r in recs:
        G[r["gol"]] = G.get(r["gol"], 0) + 1
        if r["asistencia"]:
            A[r["asistencia"]] = A.get(r["asistencia"], 0) + 1
            k = (r["asistencia"], r["gol"])
            arrows[k] = arrows.get(k, 0) + 1
    ok = lambda d: gk or d not in GK
    key = "+".join(sorted(rot, key=lambda j: int(j[1:])))
    C = D["combos"].get(key) if rot else None
    secs = {n["d"]: n["secs"] for n in C["pooled"]["nodes"]} if C else {}
    o = {frozenset((p["i"], p["j"])): p["o"] for p in C["coinc"]["pairs"]} if C else {}
    wp = {frozenset((e["i"], e["j"])): e["w"] for e in C["pooled"]["pos"]} if C else {}
    bg = sorted((e["i"], e["j"], e["w"]) for e in C["pooled"]["pos"] if ok(e["i"]) and ok(e["j"])) if C else []
    ga = {d: G.get(d, 0) + A.get(d, 0) for d in set(G) | set(A) if ok(d)}
    if view == "raw":
        nodes = ga
        arr = {k: n for k, n in arrows.items() if ok(k[0]) and ok(k[1])}
    else:
        nodes = {d: (v * 2400 / secs[d] if secs.get(d) else None) for d, v in ga.items()}
        arr = {}
        for k, n in arrows.items():
            if ok(k[0]) and ok(k[1]):
                oo = o.get(frozenset(k), 0)
                arr[k] = n * 2400 / oo if oo else None
    share = {k: (n, wp.get(frozenset(k), 0)) for k, n in arrows.items()}
    return dict(goals=len(recs), assisted=len(recs) - solo, solo=solo, links=len(arrows), nodes=nodes, arrows=arr,
                bg=bg, secs=secs, o=o, share=share, G=G, A=A, raw_arrows=arrows, key=key)


def select(pg, ids):
    pg.click("#jNone")
    for j in ids:
        pg.click(f'#jChips .chip[data-j="{j}"]')
    pg.wait_for_timeout(250)


def dbg(pg):
    return pg.evaluate("JSON.parse(JSON.stringify(window.__gaDebug))")


def view(pg, v):
    pg.click(f'#gaView button[data-v="{v}"]'); pg.wait_for_timeout(200)


def toggle(pg, sel, on):
    if pg.is_checked(sel) != on:
        pg.click(sel); pg.wait_for_timeout(200)


def got_nodes(d):
    return {int(k): v for k, v in d["nodes"].items()}


def got_arrows(d):
    return {(a, g): v for a, g, v in d["arrows"]}


def same_vals(got, exp):
    return set(got) == set(exp) and all((got[k] is None and exp[k] is None) or close(got[k], exp[k]) for k in exp)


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
    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(200)

    # ---------- no chips of its own; the header drives it ----------
    check(pg.locator("#gaChips, #gaAll, #gaNone").count() == 0, "el apartado 6 ya no tiene chips de jornada propios")
    d = dbg(pg)
    check(d["sel"] == ALL_IDS and d["view"] == "raw" and d["gk"] is True and d["bg"] is True,
          f"estado inicial: todas las jornadas, en bruto, con porteros y fondo ({d['sel']}, {d['view']}, {d['gk']}, {d['bg']})")
    kp = [pg.inner_text(f"#{i}") for i in ("gaKGoals", "gaKAssisted", "gaKSolo", "gaKLinks")]
    check(kp == ["34", "28", "6", "21"], f"J1–J8 = antigua vista «todas»: {kp}")

    # ---------- raw counts per selection ----------
    for ids in (ALL_IDS, ["J4"], ["J2"], ["J4", "J8"]):
        select(pg, ids)
        d, R = dbg(pg), ref(ids)
        st = d["stats"]
        check([st["goals"], st["assisted"], st["solo"], st["links"]] == [R["goals"], R["assisted"], R["solo"], R["links"]],
              f"{'+'.join(ids)} en bruto: {[st['goals'], st['assisted'], st['solo'], st['links']]} (ref {[R['goals'], R['assisted'], R['solo'], R['links']]})")
        kp = [int(pg.inner_text(f"#{i}")) for i in ("gaKGoals", "gaKAssisted", "gaKSolo", "gaKLinks")]
        check(kp == [R["goals"], R["assisted"], R["solo"], R["links"]], f"{'+'.join(ids)}: KPI del panel {kp}")
        check(close(st["share"], R["assisted"] / R["goals"]), f"{'+'.join(ids)}: proporción asistida {st['share']}")
        check(got_arrows(d) == R["arrows"], f"{'+'.join(ids)}: flechas = asistencias por pareja")
        gn = got_nodes(d)
        check({k: v for k, v in gn.items() if v} == R["nodes"], f"{'+'.join(ids)}: nodo = G + A")
        bgd = sorted(tuple(e) for e in d["bgEdges"])
        check(bgd == R["bg"], f"{'+'.join(ids)}: fondo = pooled.pos de {R['key'] or '—'} ({len(bgd)} aristas)")
        ends = {x for e in R["bg"] for x in e[:2]}
        check(all(k in ends for k, v in gn.items() if not v), f"{'+'.join(ids)}: los nodos con G + A = 0 son solo del fondo")
        check(pg.locator("#gaNet path.edge").count() == len(R["arrows"]) and pg.locator("#gaNet line.ga-bg").count() == len(R["bg"]),
              f"{'+'.join(ids)}: se dibujan {len(R['arrows'])} flechas y {len(R['bg'])} aristas de fondo")
    # J2 alone: no background, and a notice
    select(pg, ["J2"])
    note = pg.inner_text("#gaNote")
    check("J2" in note and pg.locator("#gaNet line.ga-bg").count() == 0, f"J2 sola: sin fondo y aviso {note!r}")
    view(pg, "p40")
    check(pg.is_visible("#gaEmpty") and "J2" in pg.inner_text("#gaEmpty"), f"J2 sola por 40 min: mensaje {pg.inner_text('#gaEmpty')!r}")
    view(pg, "raw")
    # no jornadas
    pg.click("#jNone"); pg.wait_for_timeout(200)
    check(pg.is_visible("#gaEmpty"), "sin jornadas: mensaje vacío")

    # ---------- background switch ----------
    select(pg, ["J4", "J8"])
    toggle(pg, "#gaBg", False)
    d = dbg(pg)
    check(d["bg"] is False and d["bgEdges"] == [] and pg.locator("#gaNet line.ga-bg").count() == 0 and all(got_nodes(d).values()),
          "fondo oculto: sin aristas de fondo ni nodos sin G + A")
    check(d["stats"]["bg"] is None, "fondo oculto: el panel deja de contarlo")
    toggle(pg, "#gaBg", True)
    check(dbg(pg)["stats"]["bg"]["edges"] == len(ref(["J4", "J8"])["bg"]), "fondo visible: el panel cuenta sus aristas")

    # ---------- per-40 view ----------
    for ids in (["J4", "J8"], ["J2", "J4", "J8"], ["J4"]):
        select(pg, ids); view(pg, "p40")
        d, R = dbg(pg), ref(ids, "p40")
        gn = got_nodes(d)
        check(same_vals({k: v for k, v in gn.items() if k in R["nodes"]}, R["nodes"]), f"{'+'.join(ids)} por 40: nodo = (G + A)·2400/t_i")
        check(same_vals(got_arrows(d), R["arrows"]), f"{'+'.join(ids)} por 40: flecha = a·2400/o")
        check(d["stats"]["goals"] == R["goals"], f"{'+'.join(ids)} por 40: solo jornadas con rotaciones ({d['stats']['goals']} goles)")
        note = pg.inner_text("#gaNote")
        exc = [j for j in ids if j not in ROT]
        check(all(j in note for j in exc) if exc else not any(j in note for j in ALL_IDS),
              f"{'+'.join(ids)} por 40: aviso con las excluidas {note!r}")
        low_n = {int(x) for x in pg.eval_on_selector_all("#gaNet .node.lowexp", "gs => gs.map(g => g.dataset.d)")}
        check(low_n == {k for k in gn if R["secs"].get(k, 0) < LOW}, f"{'+'.join(ids)} por 40: nodos rayados {sorted(low_n)}")
        low_e = pg.eval_on_selector_all("#gaNet path.edge.lowexp", "ps => ps.map(p => [+p.dataset.a, +p.dataset.g, +p.getAttribute('stroke-width'), p.getAttribute('stroke-dasharray')])")
        exp_low = {k for k in R["arrows"] if R["o"].get(frozenset(k), 0) < LOW}
        check({(a, g) for a, g, *_ in low_e} == exp_low and all(w <= 2 and da for *_, w, da in low_e),
              f"{'+'.join(ids)} por 40: flechas con < 20 min juntos discontinuas y ≤ 2 px ({len(low_e)})")
        ws = pg.eval_on_selector_all("#gaNet path.edge:not(.lowexp)", "ps => ps.map(p => [+p.dataset.a, +p.dataset.g, +p.getAttribute('stroke-width')])")
        if len(ws) >= 2:
            (a1, g1, w1), (a2, g2, w2) = max(ws, key=lambda x: x[2]), min(ws, key=lambda x: x[2])
            v1, v2 = R["arrows"][(a1, g1)], R["arrows"][(a2, g2)]
            check(v1 >= v2, f"{'+'.join(ids)} por 40: grosor crece con el valor")
    select(pg, ["J4", "J8"])
    R = ref(["J4", "J8"], "p40")
    # share a/w⁺ in the tooltip
    for (a, g), (n, w) in R["share"].items():
        tip = pg.evaluate(f"""(() => {{ const h = document.querySelector('#gaNet path.edge-hit[data-a="{a}"][data-g="{g}"]');
          h.dispatchEvent(new MouseEvent('mousemove', {{clientX: 300, clientY: 300, bubbles: true}}));
          const s = document.getElementById('gaTip').innerText; h.dispatchEvent(new MouseEvent('mouseleave')); return s; }})()""")
        pct = f"{round(100 * n / w)} %"
        check(f"{n}/{w}" in tip.replace(" ", "") and pct in tip, f"tooltip {a}→{g}: cuota {n}/{w} ({pct})")
    # o = 0 → "—"
    z = pg.evaluate("window.__gaArrowVal(1, 0, 0)")
    check(z["val"] is None and z["label"] == "—" and z["share"] is None, f"o = 0 y w⁺ = 0: valor y cuota «—» ({z})")
    z = pg.evaluate("window.__gaArrowVal(2, 1200, 4)")
    check(close(z["val"], 4.0) and close(z["share"], .5), f"a = 2, o = 1200 s, w⁺ = 4: 4 por 40 min, cuota 0,5 ({z})")
    # different labels
    lg40, lab40 = pg.inner_text("#gaLegend"), pg.eval_on_selector_all("#gaNet .elabel", "ts => ts.map(t => t.textContent)")
    why = pg.is_visible("#gaWhy") and pg.inner_text("#gaWhy").strip() != ""
    view(pg, "raw")
    lgr, labr = pg.inner_text("#gaLegend"), pg.eval_on_selector_all("#gaNet .elabel", "ts => ts.map(t => t.textContent)")
    check(lg40 != lgr and "40" in lg40 and "40" not in lgr, "leyenda distinta en bruto y por 40 min")
    check(all("×" in s for s in labr) and not any("×" in s for s in lab40), f"etiquetas de flecha distintas: {labr[:3]} / {lab40[:3]}")
    check(why and not pg.is_visible("#gaWhy"), "texto sobre el tiempo compartido solo en la vista por 40 min")
    th = pg.eval_on_selector_all("#gaRankHead th", "ts => ts.map(t => t.textContent)")
    view(pg, "p40")
    th40 = pg.eval_on_selector_all("#gaRankHead th", "ts => ts.map(t => t.textContent)")
    check(th != th40 and any("40" in s for s in th40) and not any("40" in s for s in th), f"tabla: columnas {th} / {th40}")

    # ---------- statistics panel ----------
    def tops(vals, n=3):
        return [[d, v] for d, v in sorted(vals.items(), key=lambda x: (-x[1], x[0]))[:n]]
    view(pg, "raw"); select(pg, ALL_IDS)
    st, R, R40 = dbg(pg)["stats"], ref(ALL_IDS), ref(ALL_IDS, "p40")
    check(st["topG"] == tops(R["G"]) and st["topA"] == tops(R["A"]), f"máximos goleadores y asistentes en bruto {st['topG']} {st['topA']}")
    g40 = {d: v * 2400 / R40["secs"][d] for d, v in R40["G"].items() if R40["secs"].get(d, 0) >= LOW}
    a40 = {d: v * 2400 / R40["secs"][d] for d, v in R40["A"].items() if R40["secs"].get(d, 0) >= LOW}
    check([x[0] for x in st["topG40"]] == [x[0] for x in tops(g40)] and all(close(x[1], y[1]) for x, y in zip(st["topG40"], tops(g40))),
          f"goleadores por 40 (≥ 20 min) {st['topG40']}")
    check([x[0] for x in st["topA40"]] == [x[0] for x in tops(a40)], f"asistentes por 40 (≥ 20 min) {st['topA40']}")
    few = sorted({d for d in set(R40["G"]) | set(R40["A"]) if R40["secs"].get(d, 0) < LOW})
    check(sorted(st["few"]) == few, f"pocos minutos: {st['few']} (ref {few})")
    mx = max(R["raw_arrows"].values())
    check(st["freq"] and all(R["raw_arrows"][(a, g)] == mx == n for a, g, n in st["freq"]), f"conexión más frecuente {st['freq']}")
    b40 = {k: n * 2400 / R40["o"][frozenset(k)] for k, n in R40["raw_arrows"].items() if R40["o"].get(frozenset(k), 0) >= LOW}
    bk = max(b40, key=b40.get)
    check(st["best40"] and tuple(st["best40"][0][:2]) == bk and close(st["best40"][0][2], b40[bk]), f"conexión con más asistencias por 40 {st['best40']} (ref {bk})")
    txt0 = pg.inner_text("#gaStats")
    toggle(pg, "#gaGK", False); txt1 = pg.inner_text("#gaStats"); toggle(pg, "#gaGK", True)
    view(pg, "p40"); txt2 = pg.inner_text("#gaStats"); view(pg, "raw")
    toggle(pg, "#gaBg", False); txt3 = pg.inner_text("#gaStats"); toggle(pg, "#gaBg", True)
    select(pg, ["J4"]); txt4 = pg.inner_text("#gaStats"); select(pg, ALL_IDS)
    check(len({txt0, txt1, txt2, txt3, txt4}) == 5, "el panel cambia con porteros, vista, fondo y cabecera")

    # ---------- goalkeepers ----------
    select(pg, ["J4", "J8"])
    for v in ("raw", "p40"):
        view(pg, v); toggle(pg, "#gaGK", False)
        d, R = dbg(pg), ref(["J4", "J8"], v, gk=False)
        check(d["gk"] is False and not set(got_nodes(d)) & GK and not any(a in GK or g in GK for a, g in got_arrows(d))
              and not any(i in GK or j in GK for i, j, _ in d["bgEdges"]), f"{v}: sin porteros ni sus flechas ni su fondo")
        check(sorted(tuple(e) for e in d["bgEdges"]) == R["bg"] and same_vals(got_arrows(d), R["arrows"]), f"{v}: el resto no cambia")
        check(not any(x[0] in GK for x in d["stats"]["topG"] + d["stats"]["topA"]), f"{v}: el panel sin porteros")
        toggle(pg, "#gaGK", True)
    view(pg, "raw")

    # ---------- highlight, detail, drag ----------
    select(pg, ALL_IDS)
    pg.locator("#s-ga").scroll_into_view_if_needed()
    pg.evaluate("""() => { const n = document.querySelector('#gaNet .node'), r = n.getBoundingClientRect();
        n.dispatchEvent(new MouseEvent('mouseenter', {bubbles: false}));
        n.dispatchEvent(new MouseEvent('mousemove', {clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, bubbles: true})); }""")
    check(pg.is_visible("#gaTip") and "#" in pg.inner_text("#gaTip"), "tooltip de nodo")
    check("#" in pg.inner_text("#gaDetail") and pg.locator("#gaNet .node.dim").count() > 0, "pasar el ratón: detalle y resaltado")
    check(pg.locator("#gaStSel").count() == 1, "el panel muestra el jugador resaltado")
    pg.evaluate("() => document.querySelector('#gaNet .node').dispatchEvent(new MouseEvent('mouseleave'))")
    pg.evaluate("() => document.querySelector('#gaRank tr').click()")
    check(pg.locator("#gaRank tr.sel").count() == 1 and pg.locator("#gaStSel").count() == 1, "clic en la tabla fija el jugador")
    pg.evaluate("() => document.querySelector('#gaRank tr.sel').click()")
    pg.wait_for_timeout(1500)
    dd = pg.eval_on_selector("#gaNet .node", "g => +g.dataset.d")
    box = pg.locator(f'#gaNet .node[data-d="{dd}"]').bounding_box()
    st_box = pg.locator("#gaStage").bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    pg.mouse.move(cx, cy); pg.mouse.down()
    tx, ty = st_box["x"] - 60, st_box["y"] + 40
    for k in range(1, 11):
        pg.mouse.move(cx + (tx - cx) * k / 10, cy + (ty - cy) * k / 10)
    pg.mouse.up(); pg.wait_for_timeout(1500)
    pos = dbg(pg)["pos"][str(dd)]
    check(pos[0] < 0, f"arrastre libre: el nodo #{dd} queda fuera de la antigua caja (x = {pos[0]:.0f})")
    pg.click("#gaFit"); pg.wait_for_timeout(200)
    nb = pg.locator(f'#gaNet .node[data-d="{dd}"]').bounding_box()
    check(nb["x"] >= st_box["x"] - 2, "«Enquadra» vuelve a mostrar todos los nodos")
    pg.click("#gaRelayout"); pg.wait_for_timeout(300)
    check(pg.locator("#gaNet .node image").count() > 0, "fotos en los nodos")

    # ---------- languages ----------
    for lang in ("ca", "es", "en"):
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(250)
        for v in ("raw", "p40"):
            view(pg, v)
            check(pg.inner_text("#gaStats").strip() != "" and pg.inner_text("#gaLegend").strip() != "", f"[{lang}] {v}: panel y leyenda")
        view(pg, "raw")
    check(pg.evaluate("[...window.__missing]") == [], f"sin claves sin traducción: {pg.evaluate('[...window.__missing]')}")
    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(250)

    # ---------- 1400 px screenshots ----------
    def shoot(path):
        hgt = pg.evaluate("document.documentElement.scrollHeight")
        pg.set_viewport_size({"width": 1400, "height": hgt}); pg.evaluate("scrollTo(0, 0)"); pg.wait_for_timeout(1800)
        r = pg.evaluate("(() => { const r = document.querySelector('#s-ga').getBoundingClientRect(); return [r.x, r.y + scrollY, r.width, r.height]; })()")
        pg.screenshot(path=path, clip={"x": r[0] - 8, "y": r[1] - 8, "width": r[2] + 16, "height": r[3] + 16})
        pg.set_viewport_size({"width": 1400, "height": 950})
    select(pg, ALL_IDS); view(pg, "raw"); pg.click("#gaRelayout"); shoot(SHOT_A)
    select(pg, ["J4", "J8"]); view(pg, "p40"); pg.click("#gaRelayout"); shoot(SHOT_B)
    view(pg, "raw")

    # ---------- 390 px ----------
    m = b.new_page(viewport={"width": 390, "height": 844})
    m.on("pageerror", lambda e: errs.append(str(e)))
    m.goto("file://" + OUT); m.fill("#pw", PW); m.click("#go"); m.wait_for_timeout(3000)
    for v in ("raw", "p40"):
        m.click(f'#gaView button[data-v="{v}"]'); m.wait_for_timeout(300)
        sw = m.evaluate("document.documentElement.scrollWidth")
        s, n = m.locator("#gaStats").bounding_box(), m.locator("#gaStage").bounding_box()
        check(sw <= 392 and s["y"] >= n["y"] + n["height"] - 1, f"390 px {v}: sin desbordamiento ({sw}) y panel debajo de la red")

    check(errs == [], f"sin errores de consola: {errs}")
    b.close()

print("\n" + ("TODO OK" if not fails else f"{len(fails)} FALLOS"))
sys.exit(1 if fails else 0)
