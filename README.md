# futifics

Analysis of the goals, assists and rotations of UNIÓ FS MARTORELL Senior A (futsal), season 2026/27, published as a [web page](https://ivancasanovaas.github.io/futifics/ufsm_senior_2627.html). The page lets coaches and players explore who plays with whom and how that relates to goals, with the jornada selector at the top driving every section. It is available in Catalan, Spanish and English.

The player data (names, photographs, goals, rotations) is encrypted inside the page. This repository contains the page, the code that generates it and the documentation. It does not contain the original data.

## Analyses

1. **Summary** of the selected jornadas: results, goals and scorers.
2. **Timelines** by jornada: who was on court at each moment, with goals and gaps in the data.
3. **Rotation duration**: how long each stint on court lasts, over all jornadas with rotation data.
4. **On-court coincidence network**: time each pair shared the court, compared with a null model that resamples the lineups segment by segment, with Benjamini–Hochberg correction.
5. **Goals for and against network**: goals scored and conceded with each pair on court, a binomial filter, and a net view (goals for minus goals against, raw or per 40 minutes together).
6. **Goals and assists network**: who assists whom, raw or normalized by the time players share the court.

The methods are described in [docs/methods.md](docs/methods.md).

## Viewing locally

Open `ufsm_senior_2627.html` in a browser, or serve the folder and open the page:

```
python3 -m http.server
# then open http://localhost:8000/ufsm_senior_2627.html
```

`index.html` redirects to the page. The page asks for a password to decrypt the data.

## Repository structure

```
index.html                  redirect to the page
ufsm_senior_2627.html       generated page (data encrypted)
generator/
  generate_site.py          reads the workbook, runs the models, encrypts and writes the page
  network_models.py         signed goal network and coincidence null model
  template.html             page template (HTML, CSS and JavaScript)
  crop_faces.py             face crops from the player photographs
docs/methods.md             methods and normalizations
tests/                      test suite (needs the private data, skips without it)
requirements.txt  LICENSE  README.md  .gitignore  .nojekyll
```

## Regenerating the page

You need the private workbooks (`ufsm.xlsx` and the per-match exports such as `ufsm_j10.xlsx`), the player photographs and the club crest (`logo.png`). None of them is in the repository.

```
pip install -r requirements.txt

# 1. Face crops: fotos/<shirt number>.jpeg -> fotos.json, plus a contact sheet to check them.
#    The contact sheet goes in figuras/, which is ignored by git.
mkdir -p figuras
python3 generator/crop_faces.py fotos fotos.json figuras/contact_sheet.jpg \
    "$(python3 -c 'import cv2; print(cv2.data.haarcascades)')haarcascade_frontalface_default.xml"

# 2. Page: choose a long passphrase and keep it out of the repository.
export UFSM_PASSWORD='a long passphrase of several words'
python3 generator/generate_site.py ufsm.xlsx generator/template.html ufsm_senior_2627.html \
    --fotos fotos.json --logo logo.png --match ufsm_j10.xlsx \
    --fcf "resultats/<team page> _ FCF.html"
```

Limit: the page precomputes every subset of the jornadas with rotation data (`2^n - 1` combinations), so the generator stops with an error above 8 of them; restrict them with `--jornadas`.

From J10 on, each match comes as its own workbook exported by the IQFUTSAL app. Pass every such file with `--match` (e.g. `--match ufsm_j10.xlsx ufsm_j11.xlsx`); see `docs/methods.md` for how it is read.

The results and fixtures come from the team page on fcf.cat, saved by hand in the browser as "Webpage, Complete" (the HTML file plus its `_files` folder with the crests). Pass the HTML file with `--fcf`. The saved page and its folder hold contact details of club delegates and are ignored by git; only the matches and the club crests go into the encrypted data.

Options: `--jornadas 4 8` restricts the jornadas with rotation data, `--sims 20000` sets the simulated matches per jornada for the null model, and `--datos datos.json` also writes the data in plain text for checking. Do not commit that file.

## Publishing with GitHub Pages

```
git remote add origin https://github.com/ivancasanovaas/futifics.git
git push -u origin main
```

Replace `ivancasanovaas` here and in the citation below with the GitHub account name. On GitHub, go to Settings, then Pages, and choose the `main` branch and the `/ (root)` folder. The page is then served at `https://ivancasanovaas.github.io/futifics/`, and `index.html` redirects to the analysis. The `.nojekyll` file tells GitHub Pages to serve the files as they are.

## Data availability and privacy

GitHub Pages on the free plan requires a public repository. If you publish it, everything committed is visible to anyone. The Excel workbook, the photographs, the generated figures and the intermediate JSON files are excluded by `.gitignore` and are not published.

The data inside the page is encrypted with AES-GCM, with a key derived from the password using PBKDF2-SHA256 with 600 000 iterations. The password is only a barrier to casual viewing. Anyone can download the file and try passwords offline, so a short or guessable password offers little protection. Use a long passphrase and never commit it, put it in a script or share it in a public place. If you need strong confidentiality for the player data, do not publish it.

The tests need the same private data and read its location from environment variables, so they contain no data. See [tests/README.md](tests/README.md).

## License

The code, documentation and analysis written in this repository by Ivan Casanovas Rodríguez are licensed under [Creative Commons Attribution 4.0 International](LICENSE) (CC BY 4.0). The license does not cover:

- the UNIÓ FS MARTORELL crest embedded in the page, which is a third-party mark;
- the crests of the other teams in the results section: each crest belongs to its club;
- the results and fixtures, taken from the Federació Catalana de Futbol website (fcf.cat); this project is not affiliated with the FCF;
- the players' photographs and names, which are personal data, encrypted in the page and not licensed;
- the raw data, which is not published.

Creative Commons does not recommend its licenses for software. If you want the code under a software license, such as MIT, you can add it for the `generator/` folder and keep CC BY 4.0 for the documentation. This repository does not do that.

© 2026 Ivan Casanovas Rodríguez

To cite: Casanovas Rodríguez, I. (2026). *futifics: analysis of goals, assists and rotations of UNIÓ FS MARTORELL Senior A* [Source code and documentation]. https://github.com/ivancasanovaas/futifics
