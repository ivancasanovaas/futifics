"""Generate the unified page ufsm_senior_2627.html (UNIÓ FS MARTORELL) with all the data encrypted.

Rotations, coincidences (null model), signed goal network per jornada (network_models.py)
and the goals-and-assists network.

DATA (encrypted block):
  players, goals, jornadas, half, netExclude   rotations and goals
  photos     ALL players with a face crop (goalkeepers included); section 5 excludes
             netExclude by itself. Section 6 (ga) also reads DATA.photos.
  signed     {"J4": build_signed(...), ...} one entry per jornada with rotations
  goals      ALL goals of all jornadas; allJ [{id,num,dia,rival,hasRot}]
  combos     {"J4","J8","J4+J8"}: coinc (null model, pairs with o/E/sd/z/p) and pooled (pooled signed network)
  ga         {players, records}: data of the assists network, with ALL jornadas of
             Gfavor (not filtered by --jornadas). No photos (DATA.photos is used) and no
             issues (they are printed to the console).

Usage:
  python3 generator/generate_site.py ufsm.xlsx generator/template.html ufsm_senior_2627.html --fotos fotos.json --logo logo.png \
      [--jornadas 4 8] [--datos datos.json] [--sims 20000]
Password: environment variable UFSM_PASSWORD (required).
"""
import argparse
import base64
import datetime
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict

import openpyxl
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from itertools import combinations

import numpy as np
from scipy.stats import binom

from match_import import load_match
from fcf_import import load_fcf
from network_models import build_signed, coinc_summary, simulate_jornada

ap = argparse.ArgumentParser()
ap.add_argument("excel"); ap.add_argument("plantilla"); ap.add_argument("salida")
ap.add_argument("--fotos", help="JSON with the face crops (crop_faces.py)")
ap.add_argument("--logo", required=True, help="club crest (PNG)")
ap.add_argument("--jornadas", type=int, nargs="+", help="restrict the jornadas with rotations (signed, combos); goals, allJ and ga always carry all of them")
ap.add_argument("--match", nargs="*", default=[], help="extra matches exported by the IQFUTSAL app (one .xlsx per match), merged as rotation jornadas")
ap.add_argument("--fcf", help="team page of fcf.cat saved as 'Webpage, Complete' (results, fixtures and crests)")
ap.add_argument("--sims", type=int, default=20000, help="simulated matches per jornada (coincidence null model)")
ap.add_argument("--datos", help="also write the data in clear text (JSON), for checking only")
args = ap.parse_args()

PHOTOS = json.load(open(args.fotos)) if args.fotos else {}
NET_EXCLUDE = [1, 13]  # goalkeepers: left out of the coincidence network
HALF = 1200            # 20:00 per half
PBKDF2_ITER = 600_000

wb = openpyxl.load_workbook(args.excel)  # no data_only: we want the real type of each cell
issues = []


def issue(code, **p):
    """Notes are stored as code + parameters; the page translates them (CA/ES/EN)."""
    issues.append({"k": code, "p": p})


def clock_secs(v, where):
    """Excel stored "mm:ss" as a time "hh:mm" (20:00 -> 20 h 00 min). It is reinterpreted."""
    if isinstance(v, datetime.time):
        if v.second or v.microsecond:
            raise ValueError(f"{where}: {v} has seconds in the time value; unexpected format")
        s = v.hour * 60 + v.minute
    elif isinstance(v, str) and re.fullmatch(r"\d{1,2}:\d{2}", v.strip()):
        m, ss = v.strip().split(":")
        s = int(m) * 60 + int(ss)
    else:
        raise ValueError(f"{where}: unrecognised time value {v!r}")
    if not 0 <= s <= HALF:
        raise ValueError(f"{where}: {s} s outside 0..{HALF}")
    return s


def fmt(s):
    return f"{s // 60}:{s % 60:02d}"


# ---------- roster ----------
roster_ws = wb["plantilla"]
roster_head = [c.value for c in roster_ws[1]]
assert roster_head[:3] == ["DORSAL", "NOMBRE", "APELLIDOS"], roster_head
# optional column POSICIÓN (e.g. "Cierre/Ala"); any other extra column is ignored
i_pos = next((i for i, h in enumerate(roster_head) if h and str(h).strip().upper() in ("POSICIÓN", "POSICION")), None)
roster = [r for r in roster_ws.iter_rows(min_row=2, values_only=True) if r[0] is not None]
firsts = defaultdict(int)
for r in roster:
    firsts[r[1].strip()] += 1
players = {}
for r in roster:
    d, n, a = r[0], r[1].strip(), r[2].strip()
    pos = str(r[i_pos]).strip() if i_pos is not None and r[i_pos] not in (None, "") else None
    players[d] = {"dorsal": d, "label": n if firsts[n] == 1 else f"{n} {a.split()[0]}", "full": f"{n} {a}", "pos": pos}


# ---------- goals ----------
def goal_time(parte, minuto, where):
    """PARTE (1P/2P) + MINUTO as a descending mm:ss clock: exact time.
    Integer MINUTO without PARTE (old format): only the match minute (approximate)."""
    if parte not in (None, ""):
        h = int(str(parte).strip()[0])
        assert h in (1, 2), f"{where}: PARTE {parte!r}"
        c = clock_secs(minuto, where)
        return {"half": h, "clock": c, "t": (h - 1) * HALF + HALF - c, "exact": True}
    if isinstance(minuto, (int, float)):
        return {"half": None, "clock": None, "t": int(minuto) * 60, "minuto": int(minuto), "exact": False}
    raise ValueError(f"{where}: cannot interpret MINUTO={minuto!r} con PARTE={parte!r}")


goals = []
gf_name = "Gfavor" if "Gfavor" in wb.sheetnames else "GA"
gf_ws = wb[gf_name]
head = [c.value for c in gf_ws[1]]
assert head[:3] == ["GOL", "ASISTENCIA", "JORNADA"] and "MINUTO" in head, head
iP = head.index("PARTE") if "PARTE" in head else None
iM = head.index("MINUTO")
for i, row in enumerate(gf_ws.iter_rows(min_row=2, values_only=True), start=2):
    g, a, j = row[0], row[1], row[2]
    if g is None:
        continue
    t = goal_time(row[iP] if iP is not None else None, row[iM], f"{gf_name} fila {i}")
    goals.append({"tipo": "favor", "gol": g, "asistencia": None if a in (0, None) else a, "jornada": j, **t})

if "Gcontra" in wb.sheetnames:
    gc_ws = wb["Gcontra"]
    head = [c.value for c in gc_ws[1]]
    assert head == ["JORNADA", "PARTE", "MINUTO"], head
    for i, (j, parte, m) in enumerate(gc_ws.iter_rows(min_row=2, values_only=True), start=2):
        if j is None:
            continue
        goals.append({"tipo": "contra", "gol": None, "asistencia": None, "jornada": j,
                      **goal_time(parte, m, f"Gcontra fila {i}")})
else:
    issue("noGcontra")

# ---------- rotations ----------
sheet_re = re.compile(r"^J(\d+)_([12])P$")
found = defaultdict(dict)
for ws in wb.worksheets:
    m = sheet_re.match(ws.title)
    if m:
        found[int(m.group(1))][int(m.group(2))] = ws

jornadas = []
for num in sorted(found):
    halves = found[num]
    if set(halves) != {1, 2}:
        issue("missingHalf", j=num, half=1 if 1 not in halves else 2)
        continue
    jdata = {"id": f"J{num}", "num": num, "halves": []}
    for h in (1, 2):
        ws = halves[h]
        header = [c.value for c in ws[1]]
        assert header[0] == "DORSAL"
        cols = header[1:]
        while cols and cols[-1] is None:
            cols.pop()
        # Columns come in (entry, exit) pairs by position; a note is raised if the header does not match.
        expected = [f"rot{k // 2 + 1}_{'entra' if k % 2 == 0 else 'sale'}" for k in range(len(cols))]
        if cols != expected:
            first = next(k for k in range(len(cols)) if cols[k] != expected[k])
            issue("badHeader", sheet=ws.title, col=first + 2, prev=cols[first - 1], got=cols[first], exp=expected[first])
        hp = {}
        for r_i, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            d = row[0]
            if d is None:
                continue
            if d not in players:
                issue("notInRoster", sheet=ws.title, d=d)
            vals = list(row[1:len(cols) + 1])
            last = max([i for i, v in enumerate(vals) if v is not None], default=-1)
            if any(v is None for v in vals[:last + 1]):
                issue("gap", sheet=ws.title, d=d)
            seq = [(i, clock_secs(v, f"{ws.title} fila {r_i}")) for i, v in enumerate(vals) if v is not None]
            rots = []
            for k in range(0, len(seq), 2):
                entra = seq[k][1]
                sale = seq[k + 1][1] if k + 1 < len(seq) else None
                rot = {"rot": k // 2 + 1, "entra": entra, "sale": sale}
                if sale is None:
                    if entra == 0:
                        rot["status"] = "vacia"
                        issue("zeroEntry", sheet=ws.title, d=d, r=rot["rot"])
                    else:
                        rot["status"] = "sin_salida"
                        issue("noExit", sheet=ws.title, d=d, r=rot["rot"], e=fmt(entra))
                elif sale > entra:
                    rot["status"] = "error"
                    issue("backwards", sheet=ws.title, d=d, r=rot["rot"], e=fmt(entra), s=fmt(sale))
                else:
                    rot["status"] = "ok"
                rots.append(rot)
            prev = None
            for rot in rots:   # overlaps within the same player (should not happen)
                if prev is not None and rot["entra"] > prev:
                    issue("overlap", sheet=ws.title, d=d, r=rot["rot"])
                prev = rot["sale"] if rot["sale"] is not None else 0
            hp[d] = rots
        jdata["halves"].append({"half": h, "sheet": ws.title, "players": hp})
    if not any(r for hh in jdata["halves"] for r in hh["players"].values()):
        issue("emptyJ", j=num)
        continue
    jornadas.append(jdata)

# Date and opponent of each jornada (sheet "jornadas"). A missing value stays None: the page shows it as unavailable.
def norm_head(v):
    return unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode().strip().upper()

info_j = {}
if "jornadas" in wb.sheetnames:
    wj = wb["jornadas"]
    head = [norm_head(c.value) for c in wj[1]]
    cj, cd, cr = head.index("JORNADA"), head.index("DIA"), head.index("RIVAL")
    for row in wj.iter_rows(min_row=2, values_only=True):
        if row[cj] is None:
            continue
        dia, rival = row[cd], row[cr]
        if isinstance(dia, (datetime.datetime, datetime.date)):
            dia = dia.strftime("%d/%m/%Y")   # short date format of the Excel file in Catalan/Spanish
        elif dia is not None:
            dia = str(dia).strip() or None
        rival = str(rival).strip() or None if rival is not None else None
        info_j[int(row[cj])] = {"dia": dia, "rival": rival}
else:
    print("warning: no \"jornadas\" sheet; the page will show date and opponent as unavailable")
# ---------- matches in the IQFUTSAL export format (one workbook per match) ----------
match_stats = {}
for path in args.match:
    mt = load_match(openpyxl.load_workbook(path))
    num = mt["jornada"]["num"]
    if num in {jd["num"] for jd in jornadas} or any(g["jornada"] == num for g in goals):
        sys.exit(f"error: J{num} from {path} is also in the main workbook")
    jornadas.append(mt["jornada"])
    goals.extend(mt["goals"])
    info_j[num] = mt["info"]
    match_stats[f"J{num}"] = mt["stats"]
    for n in mt["notes"]:
        print("note:", n["k"], n["p"])
jornadas.sort(key=lambda jd: jd["num"])
all_rot_nums = {jd["num"] for jd in jornadas}   # jornadas with a complete rotation sheet
if args.jornadas:   # only restricts the rotations; goals and allJ carry every jornada
    jornadas = [jd for jd in jornadas if jd["num"] in args.jornadas]
# shortcut: every subset of the rotation jornadas is precomputed (2^n - 1 combos, ~15 KB each plus a Monte Carlo pass), so
# more than 8 are refused. Upgrade: pool goals for/against in the browser and store per-jornada mean/variance of the overlaps.
MAX_ROT = int(os.environ.get("UFSM_MAX_ROT", 8))   # the env override only exists for the tests
if len(jornadas) > MAX_ROT:
    sys.exit(f"error: {len(jornadas)} jornadas with rotation data; at most {MAX_ROT} are supported because every subset is precomputed "
             f"(2^n - 1 combinations, the page grows exponentially). Restrict them with --jornadas, e.g. --jornadas 4 8.")
for jd in jornadas:
    jd.update(info_j.get(jd["num"], {"dia": None, "rival": None}))

for ws in wb.worksheets:
    if ws.title in ("plantilla", "jornadas", "GA", "Gfavor", "Gcontra") or sheet_re.match(ws.title):
        continue
    issue("otherSheet", sheet=ws.title)


# ---------- data of the assists network ----------
# Read with data_only=True, from every jornada in Gfavor.
wb_ga = openpyxl.load_workbook(args.excel, data_only=True)
ga_roster_ws = wb_ga["plantilla"] if "plantilla" in wb_ga.sheetnames else wb_ga.worksheets[0]
GA_NAME = "Gfavor" if "Gfavor" in wb_ga.sheetnames else "GA"
ga_ws = wb_ga[GA_NAME]
ga_issues = []
ga_issue = lambda code, **p: ga_issues.append({"k": code, "p": p})

head = [c.value for c in ga_roster_ws[1]]
assert head[:3] == ["DORSAL", "NOMBRE", "APELLIDOS"], head
ga_roster = [r for r in ga_roster_ws.iter_rows(min_row=2, values_only=True) if r[0] is not None]
first_names = Counter(str(r[1]).strip() for r in ga_roster)
ga_players = []
for dorsal, nombre, apellidos, *_ in ga_roster:
    if nombre != nombre.strip() or apellidos != apellidos.strip():
        ga_issue("spaces", d=dorsal, name=nombre)
    n, a = nombre.strip(), apellidos.strip()
    ga_players.append({"dorsal": dorsal, "label": n if first_names[n] == 1 else f"{n} {a.split()[0]}", "full": f"{n} {a}"})
for n, c in first_names.items():
    if c > 1:
        ga_issue("dupName", n=c, name=n, ds=[r[0] for r in ga_roster if r[1].strip() == n])

head = [c.value for c in ga_ws[1]]
assert head[:3] == ["GOL", "ASISTENCIA", "JORNADA"] and "MINUTO" in head, head
iP = head.index("PARTE") if "PARTE" in head else None
iM = head.index("MINUTO")
known = {p["dorsal"] for p in ga_players}
records = []
for i, row in enumerate(ga_ws.iter_rows(min_row=2, values_only=True), start=2):
    gol, asis, jor = row[0], row[1], row[2]
    if gol is None and asis is None:
        continue
    if gol is None or jor is None:
        ga_issue("incomplete", i=i, sheet=GA_NAME, g=gol, j=jor); continue
    if gol not in known:
        ga_issue("scorerNotRoster", i=i, d=gol)
    if asis not in (0, None) and asis not in known:
        ga_issue("assistNotRoster", i=i, d=asis)
    if asis == gol:
        ga_issue("selfAssist", i=i, d=gol)
    m, parte = row[iM], (row[iP] if iP is not None else None)
    rec = {"gol": gol, "asistencia": None if asis in (0, None) else asis, "jornada": jor, "half": None, "clock": None, "minuto": None}
    if isinstance(m, datetime.time):                 # Excel stored "mm:ss" as "hh:mm"
        rec["half"] = int(str(parte).strip()[0]) if parte else None
        rec["clock"] = f"{m.hour}:{m.minute:02d}"
    elif m is not None:
        rec["minuto"] = int(m)
    records.append(rec)

for g in goals:   # goals for from IQFUTSAL matches (their assists come from an optional hand-filled column)
    if g.get("fromMatch") and g["tipo"] == "favor":
        records.append({"gol": g["gol"], "asistencia": g["asistencia"], "assistUnknown": g["assistUnknown"], "jornada": g["jornada"], "half": g["half"],
                        "clock": f"{g['clock'] // 60}:{g['clock'] % 60:02d}", "minuto": None})
ga_issues.insert(0, {"k": "asist0", "p": {"sheet": GA_NAME, "n": sum(r["asistencia"] is None for r in records)}})
active = {r["gol"] for r in records} | {r["asistencia"] for r in records if r["asistencia"]}
for p in ga_players:
    if p["dorsal"] not in active:
        ga_issue("inactive", d=p["dorsal"], name=p["full"])
extra = [ws.title for ws in wb_ga.worksheets if ws.title not in (ga_roster_ws.title, GA_NAME)]
if extra:
    ga_issue("otherSheets", sheet=GA_NAME, list=", ".join(extra))

# ---------- signed goal network ----------
signed = {}
for jd in jornadas:
    gj = [g for g in goals if g["jornada"] == jd["num"]]   # only the goals of that jornada, in order
    s = build_signed(jd, gj, HALF)
    for sg in s["goals"]:                                  # id = index in gj
        src = gj[sg["id"]]
        sg["gol"], sg["asistencia"] = src["gol"], src["asistencia"]
        if src.get("assistUnknown"):
            sg["assistUnknown"] = True
    signed[jd["id"]] = s

# ---------- allJ: every known jornada ----------
nums = ({g["jornada"] for g in goals} | set(found) | set(info_j))
allJ = [{"id": f"J{n}", "num": n, "dia": info_j.get(n, {}).get("dia"), "rival": info_j.get(n, {}).get("rival"),
         "hasRot": n in {jd["num"] for jd in jornadas}} for n in sorted(nums)]


# ---------- combinations of jornadas with rotations ----------
def pooled_signed(ids, overlap):
    """Pooled signed network: weights summed; T and N summed; binomial p with the totals.
    overlap: seconds together of each pair over all jornadas in ids (from pooled_coinc). The overlaps stored in each
    layer's entries are not summed, because a jornada in which the pair did not score (or concede) has no entry in
    that layer and its time together would be lost."""
    ss = [signed[i] for i in ids]
    T = sum(s["observed"] for s in ss)
    secs = defaultdict(int)
    for s in ss:
        for n in s["nodes"]:
            secs[n["d"]] += n["secs"]
    out = {"observed": T, "nodes": [{"d": d, "secs": v} for d, v in sorted(secs.items(), key=lambda x: int(x[0]))],
           "N": {k: sum(s["N"][k] for s in ss) for k in ("pos", "neg")}}
    for layer in ("pos", "neg"):
        acc = {}
        for s in ss:
            for e in s[layer]:
                a = acc.setdefault((e["i"], e["j"]), [0, overlap[(e["i"], e["j"])]])
                a[0] += e["w"]
        N = out["N"][layer]
        out[layer] = [{"i": i, "j": j, "w": w, "overlap": o, "q": o / T, "p": float(binom.sf(w - 1, N, o / T)),
                       "rate40": w / o * 2400 if o else None}
                      for (i, j), (w, o) in sorted(acc.items(), key=lambda x: (int(x[0][0]), int(x[0][1])))]
    return out


def pooled_coinc(ids, sim_by_id):
    """Pooled coincidence: obs and sims per pair summed jornada by jornada (independent draws r)."""
    ss = [sim_by_id[i] for i in ids]
    pl = sorted({int(d) for s in ss for d in s["players"]})
    prs = list(combinations(pl, 2))
    obs = np.zeros(len(prs), dtype=np.int64)
    sims = np.zeros((args.sims, len(prs)), dtype=np.int64)
    pos = {p: n for n, p in enumerate(prs)}
    for s in ss:
        for n, (a, b) in enumerate(s["pairs"]):
            k = pos[(int(s["players"][a]), int(s["players"][b]))]
            obs[k] += s["obs"][n]
            sims[:, k] += s["sims"][:, n]
    summ = coinc_summary(obs, sims)
    return {"players": pl, "R": args.sims, "segments": sum(s["segments"] for s in ss),
            "pairs": [{"i": a, "j": b, "o": int(obs[n]), "E": round(m["E"], 3), "sd": round(m["sd"], 3),
                       "z": round(m["z"], 3), "p": m["p"]} for n, ((a, b), m) in enumerate(zip(prs, summ))]}


# The simulator works with shirt numbers as text (as they arrive after JSON); here the keys are still integers.
sim_by_id = {jd["id"]: simulate_jornada(json.loads(json.dumps(jd)), {str(d) for d in NET_EXCLUDE}, R=args.sims, seed=jd["num"])
             for jd in jornadas}
combos = {}
for r in range(1, len(jornadas) + 1):
    for sub in combinations(sorted(jornadas, key=lambda j: j["num"]), r):
        ids = [j["id"] for j in sub]
        co = pooled_coinc(ids, sim_by_id)
        combos["+".join(ids)] = {"coinc": co, "pooled": pooled_signed(ids, {(e["i"], e["j"]): e["o"] for e in co["pairs"]})}

# ---------- league results and fixtures (fcf.cat page saved by hand) ----------
fcf = load_fcf(args.fcf) if args.fcf else None
if fcf:
    for m in fcf["matches"]:
        if m["hs"] is None:
            continue
        us, them = (m["hs"], m["as"]) if m["homeUs"] else (m["as"], m["hs"])
        gf = sum(g["jornada"] == m["j"] and g["tipo"] == "favor" for g in goals)
        ga = sum(g["jornada"] == m["j"] and g["tipo"] == "contra" for g in goals)
        # goals against are not recorded for every jornada: only compared when some are
        if (gf or ga) and (gf != us or (ga and ga != them)):
            issue("fcfScore", j=m["j"], us=us, them=them, gf=gf, ga=ga)

# ---------- final data ----------
sin_foto = [d for d in players if str(d) not in PHOTOS]
if PHOTOS and sin_foto:
    issue("noPhoto", ds=sin_foto)
issue("netExcl", ds=NET_EXCLUDE)
data = {"players": players, "goals": goals, "jornadas": jornadas, "half": HALF,
        "netExclude": NET_EXCLUDE, "photos": PHOTOS,
        "signed": signed, "allJ": allJ, "combos": combos, "ga": {"players": ga_players, "records": records},
        "matchStats": match_stats, "fcf": fcf}
if args.datos:
    json.dump(data, open(args.datos, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for nombre, lista in (("rotations", issues), ("assists", ga_issues)):
    print(f"notes {nombre}:", json.dumps(lista, ensure_ascii=False))

# ---------- encryption ----------
password = os.environ.get("UFSM_PASSWORD")
if not password:
    sys.exit("error: set the environment variable UFSM_PASSWORD")
salt, iv = os.urandom(16), os.urandom(12)
key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=PBKDF2_ITER).derive(password.encode())
ct = AESGCM(key).encrypt(iv, json.dumps(data, ensure_ascii=False).encode(), None)   # ct || tag (16 B)
b64 = lambda x: base64.b64encode(x).decode()
vault = {"v": 1, "kdf": "PBKDF2-SHA256", "iter": PBKDF2_ITER, "salt": b64(salt), "iv": b64(iv), "ct": b64(ct)}
logo = "data:image/png;base64," + b64(open(args.logo, "rb").read())

html = open(args.plantilla, encoding="utf-8").read()
assert "__VAULT__" in html and "__LOGO__" in html
html = html.replace("__VAULT__", json.dumps(vault)).replace("__LOGO__", logo)
assert password not in html, "the password must not appear in the HTML"
open(args.salida, "w", encoding="utf-8").write(html)
print("jornadas:", [j["id"] for j in jornadas], "| encrypted:", len(ct) // 1024, "KB")
