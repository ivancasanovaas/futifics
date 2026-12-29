"""Reads a team page of fcf.cat saved by hand ("Webpage, Complete") and returns the team's fixtures and results.

Each match row of the page holds two crests, the two team names, the jornada ("J.n"), the score (or "VS" if not
played yet), the date (dd/mm/yy) and the kick-off time. Crests are read from the "<page>_files" folder saved
next to the page, downscaled and returned as data URIs; a missing crest is left out (the page draws initials)."""
import base64
import html
import io
import os
import re

ROW = re.compile(r'<div class="grid grid-cols-\[28px_minmax.*?(?=<div class="grid grid-cols-\[28px_minmax|DESPLEGAR LLISTAT|$)', re.S)


# Display names without sponsors; the page title keeps the full registered name.
SHORT = {"MARTORELL": "UFS Martorell", "CERVELLO": "CE Futsal Cervelló", "TR3S GAV": "CE Sala Tr3s Gavà",
         "MAGIC SANTS": "Magic Sants Futsal", "BOTIGUES": "Les Botigues de Sitges", "OLÓ": "Celler Sant Miquel d'Oló",
         "HOSPITALET": "AECS L'Hospitalet", "PIERA": "Piera FS", "VILOMARA": "Futsal Vilomara B",
         "PLA DE LLOBREGAT": "Pla de Llobregat AJ", "CORNELLA": "Cornellà CFS", "CASTELLDEFELS": "FS Castelldefels B",
         "SANT BOI": "CFS Sant Boi", "ESPLUGUES": "Penya Esplugues B"}


def short_name(full):
    for key, name in SHORT.items():
        if key in full.upper():
            return name
    return re.sub(r'\s*"A"$', "", full).title()


def _crest(path, px=96):
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    im.thumbnail((px, px))
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def load_fcf(page, us="MARTORELL"):
    s = open(page, encoding="utf-8", errors="replace").read()
    files = os.path.splitext(page)[0] + "_files"
    crests, matches = {}, []
    for row in ROW.findall(s):
        imgs = [(html.unescape(a), html.unescape(src)) for a, src in re.findall(r'<img alt="([^"]*)"[^>]*?src="([^"]*)"', row)]
        names = [html.unescape(n).strip() for n in re.findall(r'<span class="truncate">([^<]*)</span>', row)]
        j = re.search(r">J\.(\d+)<", row)
        date = re.search(r">(\d\d)/(\d\d)/(\d\d)<", row)
        hhmm = re.search(r"·\s*(\d\d:\d\d)", row)
        if len(names) != 2 or not j:
            continue
        sc = re.findall(r'font-bold text-\[#[0-9A-Fa-f]{6}\]"[^>]*>(\d+)</span>', row)
        played = len(sc) == 2
        for alt, src in imgs:
            name = re.sub(r"\s+", " ", alt).strip()
            f = os.path.join(files, os.path.basename(src))
            if name not in crests and os.path.isfile(f):
                crests[name] = _crest(f)
        home, away = (re.sub(r"\s+", " ", n) for n in names)
        m = {"j": int(j.group(1)), "home": home, "away": away, "homeUs": us in home.upper(),
             "date": f"{date.group(1)}/{date.group(2)}/20{date.group(3)}" if date else None,
             "time": hhmm.group(1) if hhmm else None,
             "hs": int(sc[0]) if played else None, "as": int(sc[1]) if played else None}
        matches.append(m)
    for m in matches:
        m["homeShort"], m["awayShort"] = short_name(m["home"]), short_name(m["away"])
    matches.sort(key=lambda m: m["j"])
    assert matches and len({m["j"] for m in matches}) == len(matches), "duplicate or missing jornadas in the saved page"
    return {"matches": matches, "crests": crests}
