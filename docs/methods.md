# Methods

This document describes how the page computes each quantity. The code is in `generator/network_models.py` (null model, signed goal network) and `generator/generate_site.py` (data reading, aggregation, encryption). The interactive parts (filters, Benjamini–Hochberg correction, per-40 views) are in `generator/template.html`.

## Data model

The private workbook has these sheets.

- `plantilla`: shirt number, first name and surname of each player.
- `Gfavor` and `Gcontra`: one row per goal for and against, with the jornada, the scorer, the assist (goals for only) and the time of the goal. The time is either exact (half and clock second) or only a minute.
- One sheet per jornada and half with rotation data (for example `J4_1P`, `J4_2P`): the intervals in which each player was on court.

From J10 on, each match is a separate workbook exported by the IQFUTSAL app (`generator/match_import.py`, option `--match`). It is recorded differently:

- There are no rotation sheets. The stints are rebuilt from the substitution log (`Cambios`, elapsed time within each half), starting from the starters and carrying the last five of the first half into the second. Times are converted to the countdown clock used everywhere else.
- A second yellow card or a red card sends the player off from that second with no replacement, as the app does, so the team plays with four on court until the end of the half (J10: shirt 3 from minute 18:55 of the second half, clock 1:05).
- Each goal comes with the five on court as listed by the app. They are checked against the rebuilt lineup; a goal where they disagree is marked as ambiguous (`conflict`) and left out of the on-court networks (J10: the goal against at minute 18:54 of the second half, clock 1:06, where three substitutions share that second).
- The app does not record assists. They can be added by hand in an `Asistencia` column of the `Goles` sheet (the assister's shirt number; empty or 0 for an unassisted goal), as was done for J10. Without that column, the goals for of the match count as goals but neither as assisted nor as unassisted. An assister who, according to the substitution log, was not on court at the time of the goal is reported by the generator (J10: Anoar's assist to Achraf at minute 13:37 of the first half).
- The per-player minute columns of the export sometimes disagree with its own substitution log (J10: shirts 1, 10 and 13). The page uses the substitution log, which is what the goal lineups also follow.
- The export also has fouls and time-outs per half, cards and shots per player. The generator reads them but the page does not show them.

All durations are in seconds. A half lasts 1200 s (20:00) and a match 2400 s (40 min). The clock counts down from 1200 to 0.

### On-court convention

A rotation covers the seconds `c` with `exit <= c < entry`, where `entry` and `exit` are clock values (entry is the larger one). A player who leaves at second `c` is therefore on court for a goal at clock `c`, and a player who enters at second `c` is not. The same convention is used for goals, overlaps and the null model.

Seconds in which no rotation covers the court are treated as gaps and removed from the observed time. A goal that falls in a gap, or that has no exact half and second, cannot be assigned a lineup and is marked as ambiguous. Ambiguous goals appear in the goal tables with the reason but never enter a network. A goal whose lineup does not have exactly five players is also ambiguous.

Goalkeepers (shirt numbers 1 and 13) are identified in the generator (`netExclude`) by shirt number, not by the position played. When a goalkeeper plays as an outfield player, or an outfield player replaces the goalkeeper (J10, second half), the null model keeps the observed number of each role in that segment. Each network section has its own switch to include or hide them.

## Coincidence network and null model ("Rotations and on-court overlap")

The observed quantity is `o_ij`, the number of seconds players `i` and `j` were on court together, summed over the selected jornadas that have rotation data.

Most pairs share time simply because they play a lot. The null model asks how much time a pair would share if the lineups were drawn at random with the same structure.

**Segments.** For each jornada and half, the match is cut into segments, the maximal intervals with a constant lineup. Segment boundaries are the observed substitution times, and segments inside data gaps are dropped.

**Resampling.** In each simulated match, every segment receives, independently, `k_gk` goalkeepers drawn among the goalkeepers of that jornada and `k_out` outfield players drawn among the outfield players, where `k_gk` and `k_out` are the counts observed in that segment. Usually this is 1 goalkeeper and 4 outfield players. In the current data, three segments of J4, second half, near the end of the match (168 s in total) have no goalkeeper on court and 5 outfield players. The model keeps those counts in those segments, and the page lists them.

**Conditional Poisson sampling.** The draw of `k` players among `n` follows the conditional Poisson (maximum-entropy, fixed-size) distribution, `P(S) ∝ Π_{i∈S} w_i` with `|S| = k`. The weights `w_i` are fitted by iterative proportional scaling so that the expected time of every player equals the time they actually played, `E[t_i] = Σ_segments duration · π_i = t_i`. The tests check that the fitted expected times match the observed ones within 1 %. A player with zero seconds gets weight zero.

**What is preserved.** Segment durations and substitution times, the role structure (goalkeeper or outfield), the total time of each player in expectation, and who was available in that jornada.

**What is not preserved.** Each player's actual pattern of stints. The null model does not know that some players tend to play together because the coach pairs them, which is what the test is designed to detect.

**Statistics.** The page uses `R = 20 000` simulated matches per jornada. For a selection of several jornadas, the simulated overlaps are added draw by draw, since jornadas are independent. For each pair:

- `E` is the mean of the simulated overlaps and `SD` their standard deviation (`ddof = 1`);
- `z = (o − E) / SD`, set to 0 when `SD = 0`;
- the two-sided Monte Carlo p-value is `p = (1 + #{|o* − E| ≥ |o − E|}) / (1 + R)`, where `o*` is a simulated overlap.

Pairs with `SD = 0`, which the model cannot vary (for example the two goalkeepers, who never share the court), are not tested.

**Multiple testing.** The Benjamini–Hochberg false discovery rate correction is applied in the browser, over the pairs that remain after the goalkeeper switch, with `q` chosen by the user. It runs in the browser because that set of pairs changes with "Include goalkeepers". The player filter ("Only selected" or highlight) only decides what is drawn and listed, never the tested family, so a pair cannot become significant by isolating it. A pair is called significant if its adjusted p-value is at most `q`, and it is coloured above or below expectation according to the sign of `o − E`. With few jornadas the smallest attainable p-value is `1 / (1 + R)`, so with many pairs no pair may pass the correction. That reflects the amount of data and does not support the null model.

## Goals for and against ("Goals and assists")

For each non-ambiguous goal, the five players on court are looked up and every one of their 10 pairs gets +1 in the layer of the goal (for or against). With several jornadas selected, all quantities are pooled over the selected jornadas that have rotation data:

- `w⁺_ij` and `w⁻_ij`: goals for and against with `i` and `j` on court together;
- `o_ij`: seconds on court together, counted over every selected jornada and not only those where the pair appears in a layer;
- `T`: total observed seconds (gaps excluded);
- `N`: number of non-ambiguous goals in each layer.

**Binomial filter.** If goals fell at random within the time played, the goals shared by a pair would follow `k_ij ~ Binomial(N, o_ij / T)`. The one-sided p-value is `P(X ≥ w_ij)`, and a link is kept when `p < α`. There is no correction for multiple comparisons. With a handful of goals per layer the test has little power, so a kept link is a hint and a dropped link says little. Each layer also reports `w_ij / o_ij · 2400`, the goals per 40 minutes together.

**Net contribution.** For a pair, `w_net = w⁺ − w⁻`, with 0 for a layer in which the pair does not appear. The normalized value is `(w⁺ − w⁻) · 2400 / o_ij`, the plus-minus of the pair per 40 minutes shared. If `o_ij = 0` there is no rate and the page shows a dash. The net network has no significance test.

**Node value and size.** In the for and against panels, a node's value is the goals for or against while the player was on court. In the net view it is the player's plus-minus, `GF − GA` on court, either raw or per 40 minutes played (`· 2400 / seconds played`). The node area is proportional to the absolute value, with a minimum radius for zero, and the same scale is used within a view. Colour carries the sign (green positive, violet negative, grey zero). Strength (sum of edge weights) is not used for size because it changes with the goalkeeper switch.

**Low exposure.** A rate per 40 minutes is unstable when it rests on little time, because one goal moves it a lot. Players with less than 20 min (1200 s) in the selection are drawn hatched in the per-40 views and are left out of the rankings. Pairs with less than 20 min together are left out of the best and worst pairs per 40 min, and their edges are drawn dashed and capped in width.

### Optimal lineup

In its own part, after the goals for and against network, the page proposes one lineup for the selected jornadas with rotation data: five players with at least one goalkeeper when goalkeepers are included, or four outfield players when they are excluded. Every combination of players with minutes in the selection is tried (at most a few thousand), and the lineup with the highest score wins; ties go to the lineup whose pairs spent more time together.

The score is the sum, over the 10 pairs of the lineup (6 without goalkeepers), of the pair's net balance per 40 minutes together shrunk towards zero:

`s_ij = (w⁺_ij − w⁻_ij) · 2400 / (o_ij + 1200)`

Adding 1200 s (20 min, the same threshold as the low-exposure rule) acts as a prior of 20 minutes with no effect. Pairs with a lot of time together keep almost their per-40 rate, while a single goal in a few seconds together is pulled close to zero instead of dominating. Pairs that never shared the court count 0, and the page lists every pair with its goals and time together. The goalkeeper shown as such is the one with more minutes; a second goalkeeper in the lineup is labelled as playing outfield. With only a few jornadas the result describes what happened; it is not a prediction.

## Goals and assists network ("Goals and assists")

Assists come from `Gfavor` (goals for), and directed arrows go from the assister to the scorer. Unassisted goals count for the scorer only. The background layer is the undirected goals-for co-presence network of section 5, for the selected jornadas that have rotation data.

**Raw view.** Node area is proportional to goals plus assists (G + A), and arrow width to the number of assists. It uses every selected jornada.

**Exposure view.** It uses only jornadas with rotation data. A node shows `(G + A) · 2400 / seconds played`. An arrow from `i` to `j` shows `a_ij · 2400 / o_ij`, where `a_ij` is the number of assists from `i` to `j` and `o_ij` the seconds both were on court. The tooltip adds `a_ij / w⁺_ij`, the share of the goals scored with both on court that came from this assist.

**Why the arrow is divided by shared time.** An assist from `i` to `j` can only happen while both are on court, so the time at risk is the time they share. Dividing by the minutes of one player would penalize a pair that rarely coincides for time in which the assist could not occur. The same 20 min rule as above applies.

## Data scope

- The jornada selector lists every jornada that has goals or rotation sheets. Jornadas without rotation sheets are marked.
- Rotation jornadas are the ones with on-court data. The match timeline, the coincidence network, the goals for and against network and the per-40-minute view of the assists network use only the selected rotation jornadas, and each shows a note naming the selected jornadas it cannot use. Section 3 (rotation durations) always uses every rotation jornada, whatever the selector says.
- The individual stats and the raw view of the assists network work with every selected jornada, rotation or not. Nothing is imputed for jornadas without rotation data: without knowing who was on court, goals in those jornadas have no lineup.
- Goals against are only available in the jornadas that have rows in `Gcontra`. Where they are missing, the against layer is empty and net values equal the goals-for layer. Absence of a record is not read as zero goals against.
- Goals with only a minute, not an exact half and second, count in the raw views and in the goal tables but cannot enter any on-court network.

## Reproducibility

`generator/generate_site.py` writes the data in plain text with `--datos`, for checking. The tests in `tests/` recompute the main quantities in Python from that file (fitted weights, brute-force Monte Carlo p-values for a pair with a different seed, pooled weights, net edges, per-40 normalizations) and compare them with what the page shows after decryption.

## Limits

The page precomputes every subset of the jornadas with rotation data (`2^n - 1` combinations, about 15 KB each plus a Monte Carlo pass), so `generate_site.py` refuses more than 8 of them and asks for `--jornadas`. A later version could pool goals for and against in the browser and store per-jornada mean and variance for the coincidence test.

## Results and fixtures

The section "Results and fixtures" lists every matchday of the team in the league, played or not, from the team page on fcf.cat saved by hand (`generator/fcf_import.py`). For each match it keeps the jornada, the two teams, the score (none if not played yet), the date and the kick-off time, and the crest of each club from the page's folder, scaled down to 96 px. Sponsor names are dropped from the displayed team names; the full registered name shows on hover. Contact details on the page are not read.

When the page is built with `--fcf`, these cards are the jornada selector for the whole page and the jornada chips of the header are hidden. The results are shown in two columns: the first round (matchdays 1 to 13) on the left and the second round on the right. The page opens with no jornada selected; tapping a card with data adds it to the selection and tapping it again removes it. "Select all" and "Clear selection" sit above the cards. Without `--fcf`, the header chips stay and work the same way, also starting empty.

The generator compares each score with the goals in the workbook and prints a note when they differ. Goals for are always compared; goals against only for the jornadas where some were recorded, because before J4 they were not.

In the individual stats, "GP" (PJ in Catalan and Spanish) counts the selected matchdays a player took part in: those where he had minutes on court and, for matchdays without rotation data, those where he scored or assisted. For those matchdays it is a lower bound, since a player who was on court without scoring or assisting does not show up.

The optimal lineup is shown as one card per player with his photograph; the goalkeeper's card has a red border. Under the name each card gives the player's position, from the optional POSICIÓN column of the `plantilla` sheet (e.g. `Cierre/Ala`), translated into the page's language; without that column it says goalkeeper or outfield player. The value of each pair is listed below the cards.

The page opens with no jornada selected and with every jornada panel (timelines, goals of each jornada) closed. The player filter of earlier versions is no longer shown, so every section covers all players.

The page has five sections after the squad (one card per player of the `plantilla` sheet, with photograph, shirt number and position): results and fixtures, individual stats, match timeline, rotations and on-court overlap (rotation length and the coincidence network), and goals and assists, with four parts in this order: the goals and assists of each matchday, the assists network, the goals for and against network, and the optimal lineup. The optimal lineup follows the goalkeeper switch of the goals for and against network. Each matchday panel (timeline, goals of each matchday) is headed by the matchday number and the opponent's name from the `jornadas` sheet.
