"""Reads one match exported by the IQFUTSAL app (one workbook per match, e.g. ufsm_j10.xlsx) and returns it in the
generator's own shapes: a rotation jornada, goals, date/opponent, extra match statistics and import notes.

The export has no per-player rotation sheets. Stints are rebuilt from the "Cambios" log (elapsed time within each half,
counting up) starting from the starters ("Titular" = Sí) and carrying the end-of-half five into the second half.
A second yellow card or a red card sends the player off from that second with no replacement, as the app does.
Times are converted to the countdown clock used everywhere else (clock = 1200 - elapsed)."""
import re

HALF = 1200


def _secs(v):
    if hasattr(v, "hour"):                      # "mm:ss" cells that Excel read as h:mm
        return v.hour * 60 + v.minute
    m, s = str(v).strip().split(":")
    return int(m) * 60 + int(s)


def _dorsal(v):
    return int(str(v).strip().split()[0])


def _rows(ws):
    head = [c.value for c in ws[1]]
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[0] not in (None, ""):
            yield dict(zip(head, r))


def load_match(wb):
    notes = []
    m = next(_rows(wb["Partidos"]))
    num = int(m["Jornada"])
    home = "Martorell" in str(m["Local"])
    rival = str(m["Visitante"] if home else m["Local"]).strip()
    y, mo, d = str(m["Fecha"])[:10].split("-")
    info = {"dia": f"{d}/{mo}/{y}", "rival": rival}

    mins = list(_rows(wb["Minutos jugadores"]))
    mins = [r for r in mins if str(r["Dorsal"] or "").strip()]   # drops the "Total equipo" row
    starters = {int(r["Dorsal"]) for r in mins if r["Titular"] == "Sí"}
    assert len(starters) == 5, f"J{num}: {len(starters)} starters"

    changes = [(int(r["Parte"]), _secs(r["Minuto"]), _dorsal(r["Sale"]), _dorsal(r["Entra"])) for r in _rows(wb["Cambios"])]
    cards = [(int(r["Parte"]), _secs(r["Minuto"]), int(r["Dorsal"]), r["Tarjeta"]) for r in _rows(wb["Tarjetas"])]
    yellows, offs = {}, []
    for h, t, dd, kind in sorted(cards):
        if kind == "Amarilla":
            yellows[dd] = yellows.get(dd, 0) + 1
        if kind == "Roja" or (kind == "Amarilla" and yellows[dd] == 2):
            offs.append((h, t, dd))

    # Events in order: within one second, substitutions are applied in the log's order, then send-offs.
    on, halves = set(starters), []
    for h in (1, 2):
        ev = [(t, 0, i, out, inn) for i, (hh, t, out, inn) in enumerate(changes) if hh == h]
        ev += [(t, 1, 0, dd, None) for hh, t, dd in offs if hh == h]
        start, stints = {dd: 0 for dd in on}, {}
        for t, kind, _, out, inn in sorted(ev):
            if out not in on:
                raise ValueError(f"J{num} {h}H {t // 60:02d}:{t % 60:02d}: #{out} leaves but is not on court")
            on.remove(out)
            stints.setdefault(out, []).append((start.pop(out), t))
            if kind == 1:
                notes.append({"k": "sentOff", "p": {"j": num, "d": out, "half": h, "t": f"{t // 60:02d}:{t % 60:02d}"}})
            else:
                assert inn not in on, f"J{num} {h}H {t}: #{inn} enters but is already on court"
                on.add(inn)
                start[inn] = t
        for dd, s0 in start.items():
            stints.setdefault(dd, []).append((s0, HALF))
        players = {}
        for dd, ss in stints.items():
            ss = [(a, b) for a, b in ss if b > a]       # in and out in the same second: no time on court
            players[dd] = [{"rot": k + 1, "entra": HALF - a, "sale": HALF - b, "status": "ok"} for k, (a, b) in enumerate(ss)]
        halves.append({"half": h, "sheet": f"J{num} (IQFUTSAL, {h}P)", "players": players})
    jornada = {"id": f"J{num}", "num": num, "halves": halves}

    # The app's own five for each goal must match the rebuilt lineup (convention: whoever leaves in that second counts,
    # whoever enters does not). A goal whose five disagrees is marked as a conflict and left out of the on-court analyses.
    def on_at(h, c):
        return {int(dd) for dd, rs in halves[h - 1]["players"].items() if any(r["sale"] <= c < r["entra"] for r in rs)}

    # The app records no assists. An "Asistencia" column (assister's shirt number; empty or 0 = unassisted) may be added
    # by hand to the "Goles" sheet; without it, the assists of the match are unknown.
    has_assists = "Asistencia" in [c.value for c in wb["Goles"][1]]
    goals = []
    for r in _rows(wb["Goles"]):
        h, el = int(r["Parte"]), _secs(r["Minuto"])
        c = HALF - el
        listed = {int(x) for x in re.findall(r"(?:^|, )(\d+) ", str(r["Quinteto en pista"] or ""))}
        fav = r["Tipo"] == "Gol a favor"
        a = r.get("Asistencia") if fav and has_assists else None
        g = {"tipo": "favor" if fav else "contra", "gol": int(r["Dorsal"]) if fav else None,
             "asistencia": int(a) if a not in (None, "", 0, "0") else None, "assistUnknown": fav and not has_assists,
             "fromMatch": True, "jornada": num, "half": h, "clock": c, "t": (h - 1) * HALF + el, "exact": True}
        if g["asistencia"] and g["asistencia"] not in on_at(h, c):
            notes.append({"k": "assistOffCourt", "p": {"j": num, "half": h, "t": f"{el // 60:02d}:{el % 60:02d}",
                                                       "scorer": g["gol"], "assist": g["asistencia"]}})
        if listed and listed != on_at(h, c):
            g["conflict"] = True
            notes.append({"k": "fiveConflict", "p": {"j": num, "half": h, "t": f"{el // 60:02d}:{el % 60:02d}",
                                                     "listed": sorted(listed), "rebuilt": sorted(on_at(h, c))}})
        goals.append(g)
    goals.sort(key=lambda g: g["t"])

    # Minutes in the export's own minute columns that disagree with the substitution log by more than 5 s.
    for r in mins:
        dd = int(r["Dorsal"])
        for h, col in ((1, "Min 1ª parte"), (2, "Min 2ª parte")):
            rebuilt = sum(x["entra"] - x["sale"] for x in halves[h - 1]["players"].get(dd, []))
            if abs(rebuilt - _secs(r[col])) > 5:
                notes.append({"k": "minutesDiff", "p": {"j": num, "d": int(dd), "half": h,
                                                        "sheet": _secs(r[col]), "rebuilt": rebuilt}})

    fouls = [r for r in _rows(wb["Faltas"]) if r["Parte"] in (1, 2)]
    us, them = ("Faltas local", "Faltas visitante") if home else ("Faltas visitante", "Faltas local")
    tus, tthem = ("T. muerto local", "T. muerto visitante") if home else ("T. muerto visitante", "T. muerto local")
    stats = {
        "home": home,
        "fouls": [{"half": int(r["Parte"]), "us": int(r[us]), "them": int(r[them]),
                   "toUs": r[tus] == "Sí", "toThem": r[tthem] == "Sí"} for r in fouls],
        "cards": [{"d": dd, "kind": "Y" if k == "Amarilla" else "R", "half": h, "clock": HALF - t} for h, t, dd, k in sorted(cards)],
        "sentOff": [{"d": dd, "half": h, "clock": HALF - t} for h, t, dd in offs],
        "shots": [{"d": int(r["Dorsal"]), "shots": int(r["Tiro"] or 0), "on": int(r["Tiro a puerta"] or 0),
                   "off": int(r["Tiro fuera"] or 0)} for r in mins],
    }
    return {"jornada": jornada, "goals": goals, "info": info, "stats": stats, "notes": notes}
