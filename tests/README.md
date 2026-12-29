# Tests

The tests check the generator against independent recomputations in Python and drive the generated page with Playwright. They use the private data, so they read its location from environment variables and skip when any of them is missing. No data and no password are stored here.

| Variable | Content |
|---|---|
| `UFSM_EXCEL` | path to the private workbook `ufsm.xlsx` |
| `UFSM_FOTOS` | path to `fotos.json`, written by `generator/crop_faces.py` |
| `UFSM_LOGO` | path to the club crest `logo.png` |
| `UFSM_MATCH` | path to a match exported by the IQFUTSAL app (e.g. `ufsm_j10.xlsx`), for `test_match.py` only |
| `UFSM_FCF` | path to the team page saved from fcf.cat, for `test_fcf.py` (its other test needs no data) and `test_v2_results.py` |
| `UFSM_PASSWORD` | passphrase used to encrypt the page |

## Setup

```
pip install -r requirements.txt
playwright install chromium
```

## Running

From the repository root:

```
export UFSM_EXCEL=/path/to/ufsm.xlsx UFSM_FOTOS=/path/to/fotos.json UFSM_LOGO=/path/to/logo.png
export UFSM_PASSWORD='the passphrase'
pytest tests -q
```

Without the variables, `pytest tests -q` reports every test as skipped.

## Contents

- `test_null.py`: the coincidence null model (segments, fitted weights, simulated lineup sizes, observed overlap, p-value definition, seed stability).
- `test_signed.py`: the signed goal network (on-court lineups, weights, binomial p-values, ambiguous goals).
- `test_gen2.py`: the generator output after decrypting the page.
- `test_v2_layout.py`, `test_v2_coinc.py`, `test_v2_signed.py`, `test_v2_ga.py`: Playwright tests of every section of the page in Catalan, Spanish and English. They are scripts that print `OK` or `FAIL` per check and exit non-zero on a failure.

`pytest` does not import the four `test_v2_*.py` scripts. `test_scripts.py` runs each one as a subprocess and fails if it exits with a non-zero status. They can also be run directly, for example `python3 tests/test_v2_ga.py`. They are slow because they open a browser and generate the page several times.
