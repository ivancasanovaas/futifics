"""fcf_import on a small hand-made page with the structure of a saved fcf.cat team page (no private data)."""
import os, struct, tempfile, zlib
import html
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "generator"))
import fcf_import

ROW = '''<div class="grid grid-cols-[28px_minmax(0,1fr)_auto]"><img alt="{he}" src="./p_files/{hf}">
<span class="truncate">{h}</span><span>J.{j}</span>{score}<span>{d}</span><span>· {t}</span>
<span class="truncate">{a}</span><img alt="{ae}" src="./p_files/{af}"></div>'''
PLAYED = '<span class="font-bold text-[#181D50]">{hs}</span><span>-</span><span class="font-bold text-[#F30000]">{as_}</span>'


def png(path):
    raw = b"\x00\xff\x00\x00"
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def test_parse():
    d = tempfile.mkdtemp()
    os.mkdir(os.path.join(d, "p_files")); png(os.path.join(d, "p_files", "m.png"))
    us, cv = 'BAR X UNIO FUTBOL SALA MARTORELL "A"', 'CE FUTSAL CERVELLO TAPIA "A"'
    rows = [ROW.format(he=html.escape(cv), ae=html.escape(us), h=cv, hf="none.png", a=us, af="m.png", j=2, score=PLAYED.format(hs=1, as_=2), d="04/10/26", t="18:00"),
            ROW.format(he=html.escape(us), ae=html.escape(cv), h=us, hf="m.png", a=cv, af="none.png", j=1, score="<span>VS</span>", d="09/01/27", t="17:00")]
    page = os.path.join(d, "p.html")
    open(page, "w", encoding="utf-8").write("<html>" + "".join(rows) + "DESPLEGAR LLISTAT</html>")
    r = fcf_import.load_fcf(page)
    m1, m2 = r["matches"]                       # sorted by jornada
    assert (m1["j"], m1["hs"], m1["as"], m1["homeUs"], m1["date"]) == (1, None, None, True, "09/01/2027")
    assert (m2["j"], m2["hs"], m2["as"], m2["homeUs"], m2["time"]) == (2, 1, 2, False, "18:00")
    assert (m2["homeShort"], m2["awayShort"]) == ("CE Futsal Cervelló", "UFS Martorell")
    assert list(r["crests"]) == [us] and r["crests"][us].startswith("data:image/png;base64,")   # a missing crest file is left out


def test_saved_page():
    page = os.environ.get("UFSM_FCF")
    if not (page and os.path.isfile(page)):
        return
    r = fcf_import.load_fcf(page)
    assert [m["j"] for m in r["matches"]] == list(range(1, len(r["matches"]) + 1))
    assert all(m["homeUs"] != ("MARTORELL" in m["away"].upper()) for m in r["matches"])
