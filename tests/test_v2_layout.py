"""Playwright test of the header and sections 1-3: jornada selector with every jornada, timelines by jornada,
section 3 with every jornada that has rotations, and the order of sections 4 and 5.

Usage: UFSM_EXCEL=... UFSM_FOTOS=... UFSM_LOGO=... UFSM_PASSWORD=... python3 tests/test_v2_layout.py (skips when any is missing)
Writes the page and its clear-text data to the temporary folder with generate_site.py.
"""
import json
import os
import subprocess
import sys

import _env

PW = _env.skip_script()

from playwright.sync_api import sync_playwright

OUT, DATOS = "/tmp/v3.html", "/tmp/v3.json"
SHOT = os.path.join(_env.TMP, "futifics_t3.png")
_env.generate(OUT, DATOS)
D = json.load(open(DATOS))
ALL_IDS = [j["id"] for j in D["allJ"]]
NOROT = [j["id"] for j in D["allJ"] if not j["hasRot"]]
ROT = [j["id"] for j in D["jornadas"]]
HAS_GC = sorted(set(ROT) | {"J%d" % g["jornada"] for g in D["goals"] if g["tipo"] == "contra"}, key=lambda j: int(j[1:]))
N_ROT = sum(1 for j in D["jornadas"] for h in j["halves"] for rs in h["players"].values() for r in rs if r["status"] == "ok")

ORDER = ["s-summary", "s-timeline", "s-dist", "s-net", "s-signed", "s-ga"]
S2 = {"ca": "2 · Línies temporals per jornada", "es": "2 · Líneas temporales por jornada", "en": "2 · Timelines by matchday"}
NUM = {"s-net": "4 · ", "s-signed": "5 · ", "s-ga": "6 · "}
fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


def select(pg, ids):
    pg.click("#jNone")
    for j in ids:
        pg.click(f'#jChips .chip[data-j="{j}"]')
    pg.wait_for_timeout(250)


def panels(pg):
    return pg.eval_on_selector_all("#timeline details", "ds => ds.map(d => [d.dataset.j, d.open, d.querySelector('summary').innerText.trim()])")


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

    for lang in ("ca", "es", "en"):
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(300)
        pg.click("#jAll"); pg.wait_for_timeout(250)
        # ---- header ----
        chips = pg.eval_on_selector_all("#jChips .chip", "cs => cs.map(c => [c.dataset.j, c.classList.contains('norot'), c.title, c.classList.contains('on')])")
        check([c[0] for c in chips] == ALL_IDS, f"[{lang}] chips J1…J8: {[c[0] for c in chips]}")
        check([c[0] for c in chips if c[1]] == NOROT and all(c[2] for c in chips if c[1]) and not any(c[2] for c in chips if not c[1]),
              f"[{lang}] marca «sin rotaciones» en {[c[0] for c in chips if c[1]]}")
        check(all(c[3] for c in chips), f"[{lang}] por defecto (Totes) todas seleccionadas")
        check(pg.locator("#jInfo .match").count() == len(ALL_IDS), f"[{lang}] el resumen muestra fecha y rival de las {len(ALL_IDS)} jornadas")
        note = pg.inner_text("#sumNoRot").split(". ")[0]   # the first sentence: jornadas without rotations
        check(all(j in note for j in NOROT) and not any(j in note for j in ROT), f"[{lang}] el resumen nombra las jornadas sin rotaciones: {note!r}")
        # ---- section 2 ----
        h2 = pg.inner_text("#s-timeline > h2").strip()
        check(h2.startswith(S2[lang]), f"[{lang}] título del apartado 2: {h2!r}")
        ps = panels(pg)
        check([x[0] for x in ps] == ROT, f"[{lang}] un panel por jornada con rotaciones: {ps}")
        check([x[2] for x in ps] == ROT, f"[{lang}] la cabecera del panel solo muestra la jornada")
        # ---- section 3 ----
        scope = pg.inner_text("#distScope")
        check(all(j in scope for j in ROT) and not any(j in scope for j in NOROT), f"[{lang}] el apartado 3 nombra {ROT}: {scope!r}")
        # ---- order ----
        ids = pg.eval_on_selector_all("main > section", "ss => ss.map(s => s.id)")
        check(ids == ORDER, f"[{lang}] apartados en orden {ids}")
        h2s = pg.eval_on_selector_all("main > section > h2", "hs => hs.map(h => h.innerText.trim())")
        check(all(h.startswith(f"{i} · ") for i, h in enumerate(h2s, 1)), f"[{lang}] títulos numerados 1-6: {h2s}")
        links = pg.eval_on_selector_all("#toc a", "as => as.map(a => [a.getAttribute('href'), a.innerText.trim()])")
        check([h for h, _ in links] == ["#" + s for s in ORDER] and all(tx.startswith(f"{i} · ") for i, (_, tx) in enumerate(links, 1)),
              f"[{lang}] índice en el mismo orden y numeración: {links}")
        for sid, n in NUM.items():
            check(pg.inner_text(f"#{sid} > h2").strip().startswith(n), f"[{lang}] #{sid} empieza por {n!r}")
    check(pg.evaluate("[...window.__missing]") == [], f"sin claves sin traducción: {pg.evaluate('[...window.__missing]')}")

    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(300)

    # ---- panels: open by default and toggled independently ----
    select(pg, ["J4"])
    check(panels(pg) == [["J4", True, "J4"]], f"una sola jornada: panel abierto {panels(pg)}")
    select(pg, ["J4", "J8"])
    ps = panels(pg)
    check([x[1] for x in ps] == [False, True], f"varias jornadas: solo la más reciente abierta {ps}")
    check(not any(w in pg.inner_text("#timeline") for j in D["allJ"] if j["id"] in ROT for w in (j["dia"], j["rival"]) if w),
          "dentro de los paneles no hay fecha ni rival")
    pg.click('#timeline details[data-j="J4"] > summary'); pg.wait_for_timeout(150)
    check([x[1] for x in panels(pg)] == [True, True], "abrir J4 no cierra J8")
    pg.click('#timeline details[data-j="J8"] > summary'); pg.wait_for_timeout(150)
    check([x[1] for x in panels(pg)] == [True, False], "cerrar J8 no cierra J4")
    pg.click("#pChips .chip >> nth=0"); pg.wait_for_timeout(250)
    check([x[1] for x in panels(pg)] == [True, False], "el estado de los paneles se mantiene al tocar otros controles")
    check(pg.locator('#timeline details[data-j="J4"] svg').count() == 1, "el panel J4 tiene su línea temporal")
    pg.click("#pAll"); pg.wait_for_timeout(250)

    # ---- J2 only: notice ----
    select(pg, ["J2"])
    tl = pg.inner_text("#timeline")
    check(pg.locator("#timeline details").count() == 0 and "J2" in tl, f"solo J2: aviso en el apartado 2 {tl!r}")
    check("J2" in pg.inner_text("#sumNoRot"), "solo J2: el resumen lo indica")
    check(pg.locator("#jInfo .match").count() == 1, "solo J2: tarjeta de fecha y rival")

    # ---- section 3 independent of the selector ----
    counts = {}
    for name, ids in [("J4", ["J4"]), ("J8", ["J8"]), ("J2", ["J2"]), ("cap", [])]:
        select(pg, ids)
        counts[name] = pg.locator("#distAll .pt").count()
    check(set(counts.values()) == {N_ROT}, f"apartado 3: mismos puntos con cualquier selección y = {N_ROT}: {counts}")
    pg.click("#hideGK"); pg.wait_for_timeout(150)
    check(pg.locator("#distAll .pt").count() < N_ROT, "apartado 3: ocultar porteros sigue funcionando")
    pg.click("#hideGK")
    pg.click('#halfSel button[data-h="1"]'); pg.wait_for_timeout(150)
    n1 = pg.locator("#distAll .pt").count()
    check(0 < n1 < N_ROT, f"apartado 3: selector de parte ({n1})")
    pg.click('#halfSel button[data-h="both"]')

    # ---- all panels closed: the controls keep working ----
    pg.click("#jAll"); pg.wait_for_timeout(250)
    for d in pg.query_selector_all("#timeline details[open] > summary"):
        d.click()
    pg.wait_for_timeout(150)
    check(not any(x[1] for x in panels(pg)), "todos los paneles cerrados")
    kp = pg.inner_text("#kpis")
    select(pg, ["J8"]); pg.wait_for_timeout(150)
    check(pg.inner_text("#kpis") != kp, "con los paneles cerrados el selector de jornadas sigue actualizando el resumen")
    pg.click("#pChips .chip >> nth=0"); pg.wait_for_timeout(200)
    check(pg.locator("#ptable tbody tr").count() == 1, "con los paneles cerrados el filtro de jugadores sigue funcionando")
    pg.click("#pAll"); pg.wait_for_timeout(200)
    select(pg, ["J4", "J8"])
    pg.click('#timeline details[data-j="J4"] > summary'); pg.wait_for_timeout(200)
    w = pg.evaluate("document.querySelector('#timeline details[data-j=\"J4\"] svg').getBoundingClientRect().width")
    check(w > 900, f"un panel abierto después tiene el ancho completo ({w:.0f} px)")

    # ---- goals against only where they were recorded ----
    def goals_kpi():
        return pg.eval_on_selector("#kpis .kpi:last-child", "k => [k.querySelector('b').innerText, k.querySelector('small')?.innerText || '']")
    gf = lambda js: sum(1 for g in D["goals"] if g["tipo"] == "favor" and "J%d" % g["jornada"] in js)
    gc = lambda js: sum(1 for g in D["goals"] if g["tipo"] == "contra" and "J%d" % g["jornada"] in js)
    pg.click("#jAll"); pg.wait_for_timeout(250)
    v, sub = goals_kpi()
    check(v == f"{gf(ALL_IDS)} – {gc(HAS_GC)}" and all(j in sub for j in HAS_GC) and not any(j in sub for j in NOROT),
          f"totes: GC comptats només a {HAS_GC}, i el subtítol ho diu: {v!r} / {sub!r}")
    note = pg.inner_text("#sumNoRot")
    check("en contra només consten a " + ", ".join(HAS_GC) in note, f"totes: la nota diu on consten els GC: {note!r}")
    select(pg, ["J2"])
    v, sub = goals_kpi()
    check(v == f"{gf(['J2'])} – —" and sub != "", f"només J2: GC «—» i no «0»: {v!r} / {sub!r}")
    select(pg, ["J4", "J8"])
    v, sub = goals_kpi()
    check(v == f"{gf(ROT)} – {gc(ROT)}" and sub == "" and pg.inner_text("#sumNoRot") == "", f"J4+J8: marcador sense avisos {v!r}")
    for lang, word in (("es", "todas las jornadas"), ("en", "all selected")):
        pg.click(f'#langSel button[data-lang="{lang}"]'); pg.wait_for_timeout(200)
        check(word in pg.inner_text("#kpis .kpi:last-child span"), f"[{lang}] l'etiqueta dels gols diu que cobreix totes les jornades")
    pg.click('#langSel button[data-lang="ca"]'); pg.wait_for_timeout(200)
    check("totes les jornades" in pg.inner_text("#kpis .kpi:last-child span"), "[ca] l'etiqueta dels gols diu que cobreix totes les jornades")

    # ---- the player filter is not lost when no selected jornada has rotations ----
    pg.click("#pChips .chip >> nth=0"); pg.wait_for_timeout(200)
    one = pg.locator("#distAll .pt").count()
    sel_txt = pg.inner_text("#pChips .chip.on")
    select(pg, ["J2"])
    check(pg.locator("#pChips .chip").count() > 0 and pg.locator("#pChips .chip.on").count() == 1, "només J2: els xips de jugadors es mantenen, amb la selecció")
    check(pg.locator("#distAll .pt").count() == one < N_ROT, f"només J2: l'apartat 3 continua filtrat ({one})")
    check(pg.locator("#ptable .empty").count() == 1, "només J2: la taula del resum avisa que el jugador no té dades")
    select(pg, ["J4", "J8"])
    check(pg.locator("#pChips .chip.on").count() == 1 and pg.inner_text("#pChips .chip.on") == sel_txt, "tornant a J4+J8 es recupera la selecció de jugadors")
    check(pg.locator("#ptable tbody tr").count() == 1, "J4+J8: la taula torna a mostrar el jugador triat")
    pg.click("#pAll"); pg.wait_for_timeout(200)

    check(not errs, f"sin errores de consola: {errs}")

    # ---- screenshot: sections 1-2 with J4 and J8 ----
    pg.click("#jNone"); pg.click('#jChips .chip[data-j="J4"]'); pg.click('#jChips .chip[data-j="J8"]'); pg.wait_for_timeout(300)
    top = pg.evaluate("document.querySelector('#s-summary').getBoundingClientRect().top + scrollY")
    bot = pg.evaluate("document.querySelector('#s-timeline').getBoundingClientRect().bottom + scrollY")
    pg.set_viewport_size({"width": 1400, "height": int(bot) + 40})
    pg.wait_for_timeout(400)
    pg.screenshot(path=SHOT, clip={"x": 0, "y": 0, "width": 1400, "height": bot + 20}, full_page=True)
    b.close()

print(f"\n{len(fails)} fallos" if fails else "\nTodo OK")
sys.exit(1 if fails else 0)
