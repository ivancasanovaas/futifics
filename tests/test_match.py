"""IQFUTSAL match import (J10): rotations rebuilt from the substitution log, send-off, conflict goal, no assists."""
import os
import openpyxl
import pytest
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "generator"))
from match_import import load_match

PATH = os.environ.get("UFSM_MATCH", "")
pytestmark = pytest.mark.skipif(not os.path.exists(PATH), reason="private match file not available")


@pytest.fixture(scope="module")
def m():
    return load_match(openpyxl.load_workbook(PATH))


def secs(m, half, d):
    return sum(r["entra"] - r["sale"] for r in m["jornada"]["halves"][half - 1]["players"].get(d, []))


def test_goals_and_assists(m):
    fav = [g for g in m["goals"] if g["tipo"] == "favor"]
    assert len(fav) == 4 and len(m["goals"]) == 12
    if any(g["assistUnknown"] for g in fav):            # export as the app writes it: no "Asistencia" column
        assert all(g["assistUnknown"] and g["asistencia"] is None for g in fav)
    else:                                               # with the hand-filled column (J10: 5→9, 3→10, 9→3, unassisted)
        assert [(g["asistencia"], g["gol"]) for g in fav] == [(5, 9), (3, 10), (9, 3), (None, 3)]


def test_send_off_ends_the_stint(m):
    assert secs(m, 2, 3) == 12 * 60 + 8                       # second yellow at 2H 18:55 → off for the last 65 s
    assert m["stats"]["sentOff"] == [{"d": 3, "half": 2, "clock": 65}]


def test_only_one_goal_conflicts(m):
    bad = [g for g in m["goals"] if g.get("conflict")]
    assert len(bad) == 1 and bad[0]["half"] == 2 and bad[0]["clock"] == 1200 - (18 * 60 + 54)


def test_five_on_court_except_after_send_off(m):
    h2 = m["jornada"]["halves"][1]["players"]
    for c in range(0, 1200):
        n = sum(any(r["sale"] <= c < r["entra"] for r in rs) for rs in h2.values())
        assert n == (4 if c < 65 else 5), c
