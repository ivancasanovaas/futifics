"""Results and fixtures as the jornada selector: built with --fcf (UFSM_FCF = the team page saved from fcf.cat)."""
import os, sys
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env

PW = _env.skip_script()
FCF = os.environ.get("UFSM_FCF")
if not (FCF and os.path.isfile(FCF)):
    print("SKIP: UFSM_FCF not set"); sys.exit(0)
MATCH = os.environ.get("UFSM_MATCH")
HTML = os.path.join(_env.TMP, "futifics_results.html")
D = _env.generate(HTML, os.path.join(_env.TMP, "futifics_results.json"),
                  extra=["--sims", "200", "--fcf", FCF] + (["--match", MATCH] if MATCH else []))
ALL = [j["id"] for j in D["allJ"]]
fails = []
def check(ok, msg): print(("OK   " if ok else "FAIL ") + msg); ok or fails.append(msg)

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 1000})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("file://" + HTML); pg.fill("#pw", PW); pg.click("#go")
    pg.wait_for_selector("#app:not([hidden])", timeout=60000); pg.wait_for_timeout(800)
    n = lambda sel: pg.locator(sel).count()
    sel = lambda: pg.evaluate("[...document.querySelectorAll('#rsGrid .rc.sel')].map(c => c.dataset.j)")
    check(n("#rsGrid .rc") == len(D["fcf"]["matches"]), "one card per match")
    cols = pg.evaluate("[...document.querySelectorAll('#rsGrid .rs-col')].map(c => [...c.querySelectorAll('.rc')].map(r => +r.dataset.j.slice(1)))")
    half = (len(D["fcf"]["matches"]) + 1) // 2
    check(len(cols) == 2 and cols[0] == list(range(1, half + 1)) and cols[1] == list(range(half + 1, len(D["fcf"]["matches"]) + 1)),
          f"two columns: first round left, second round right ({[c[:1] + c[-1:] for c in cols]})")
    xs = pg.evaluate("[...document.querySelectorAll('#rsGrid .rs-col')].map(c => c.getBoundingClientRect().x)")
    check(len(xs) == 2 and xs[1] > xs[0] + 300, f"the columns sit side by side ({xs})")
    check(n("#squad .sg-best-p") == len(D["players"]) and n("#squad .sg-best-ph") == len(D["players"]), "squad: one card with photo (or number) per player")
    check(not pg.is_visible("#jRow"), "the header has no jornada chips: the cards are the selector")
    check(n("#rsRec, .rs-stat, .rs-form") == 0, "no season record or form strip")
    check(sel() == [] and pg.is_disabled("#rsNone"), "starts with nothing selected")
    has = pg.evaluate("[...document.querySelectorAll('#rsGrid .rc.has')].map(c => c.dataset.j)")
    check(set(has) == set(ALL), f"cards with data = jornadas of the page ({has})")
    pg.click(f'#rsGrid .rc[data-j="{has[0]}"]'); pg.wait_for_timeout(200)
    check(sel() == [has[0]], f"tap selects {has[0]}")
    pg.click(f'#rsGrid .rc[data-j="{has[0]}"]'); pg.wait_for_timeout(200)
    check(sel() == [], "tap again removes it")
    pg.click("#rsAll"); pg.wait_for_timeout(300)
    check(sorted(sel()) == sorted(ALL) and pg.is_disabled("#rsAll"), "«select all» selects every jornada with data")
    rot = [j["id"] for j in D["jornadas"]]
    if rot:
        imgs = n("#sgBest .sg-best-p img.sg-best-ph") + n("#sgBest .sg-best-p .sg-best-noph")
        check(imgs == n("#sgBest .sg-best-p") > 0 and n("#sgBest svg") == 0, "optimal lineup: a photo on every card, no network")
        cards = pg.evaluate("[...document.querySelectorAll('#sgBest .sg-best-p')].map(c => [+c.querySelector('.sg-best-n').textContent.slice(1), c.querySelector('small').textContent])")
        players = {p_["dorsal"]: p_ for p_ in (D["players"].values() if isinstance(D["players"], dict) else D["players"])}
        withpos = [(d, sub) for d, sub in cards if players.get(d, {}).get("pos")]
        check(all(sub and "Jugador de camp" not in sub for _, sub in withpos), f"cards show the roster position: {cards}")
    pg.click("#rsNone"); pg.wait_for_timeout(200)
    check(sel() == [], "«clear selection» empties it")
    pg.click("#rsGrid .rc.has"); pg.press("#rsGrid .rc.has >> nth=0", "Enter"); pg.wait_for_timeout(200)
    check(sel() == [], "Enter toggles a card too")
    for lg in ("es", "en", "ca"):
        pg.click(f'#topbar button[data-lang="{lg}"]'); pg.wait_for_timeout(250)
    check(pg.evaluate("[...(window.__missing||[])]") == [] and not errs, f"no errors or missing keys: {errs}")
    b.close()
print("All OK" if not fails else f"{len(fails)} failures"); sys.exit(1 if fails else 0)
