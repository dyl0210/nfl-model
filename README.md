# NFL model

A sides/totals model built to the playbook in ManiBetz's "build me a model" thread:
real dev environment + git, free data with historical odds, a simple baseline first,
leak-free walk-forward backtesting, adversarial audit, forward (paper) testing, and
granular metrics beyond ROI.

## Data (free)
- `data/games.csv` — nflverse schedule/results with **closing** spread, total, moneyline and juice (1999–present).
- `data/team_games.parquet` — nflverse play-by-play (2006–present) reduced to per-team-game EPA/play,
  neutral-situation EPA, success rate, pass/rush EPA.

## Pipeline
```
python3 src/fetch.py 2006        # pbp -> team_games.parquet (~2 min)
python3 src/features.py          # pre-game features -> features.parquet
cd src && python3 run.py         # DEV selection + one HOLDOUT score -> reports/
python3 src/paper.py refresh     # weekly: new results + lines
python3 src/paper.py grade       # grade paper bets, CLV vs close
python3 src/paper.py pick        # log new paper bets at current lines
```

## Models
All features use only games before the one being predicted.
- **Elo** (MOV-adjusted, 67% season carryover).
- **EPA ratings**: exponentially weighted (6-game half-life) offense/defense EPA, success rate,
  pass/rush splits, 50% season carryover; matchup = my offense + their defense allowed.
- Context: neutral site, division, rest differential, QB change, dome, wind.
- Each feature set is fit two ways with ridge regression:
  `raw` (predict margin/total directly) and `resid` (predict *actual − closing line*, i.e. start
  from the market and nudge it).

## Validation protocol (fixed before results were seen)
- Walk-forward by season: train on all seasons before S, test on S.
- DEV = 2010–2021 picks the model (lowest RMSE) and edge threshold (best ROI with ≥300 bets).
- HOLDOUT = 2022–2026, scored once with that config.
- 40 configs tried on DEV → Bonferroni-adjusted p-values in `reports/dev_grid.csv`.
- ROI CIs use a week-block bootstrap (bets in the same week are correlated).

## Results — see `reports/summary.md`, `reports/audit.md`
Short version: **no demonstrated edge.** The closing line is more accurate than every
standalone model; market-anchored ("resid") models roughly tie it. Selected configs lost money in
the holdout, and nothing survives multiple-testing correction on DEV.

## Known limitations
- Backtest bets are graded **at the closing line**, so CLV is zero by construction; real CLV is only
  measurable in the paper log (line taken vs. later close).
- No opening/intraday odds (that needs a paid source such as The Odds API).
- No injuries beyond a starting-QB-change flag, no weather beyond wind/dome.

## Audit (reports/audit.md) — fixes applied
An independent adversarial review found and we fixed:
- **Critical:** relocated-team codes (OAK/SD/STL in games vs LV/LAC/LA in pbp) never joined, zeroing
  ~11% of DEV games' EPA ratings. Now mapped, with an assertion that every played game joins.
- **Major:** `wind` is recorded at game time (look-ahead) and often missing — removed from totals.
Confirmed clean: no leakage of a game's own outcome into its features; all 236 holdout bets re-graded
with 0 mismatches. Verdict after fixes is unchanged: no demonstrated edge on sides or totals.
Open minor items: QB-change flag uses the actual starter (fine only if picks are made after
inactives are announced); EW ratings start at 0 each franchise; holdout tables in summary.md show
every model, so treat holdout comparisons beyond the chosen config as exploratory.

## More experiments
- `src/injuries.py` + `src/run_injuries.py` → `reports/injuries.md`: pre-game injury report × prior snap share.
  This helps standalone models (holdout p≈0.03) but adds nothing on top of the closing line, so the market prices injuries.
- `src/eda.py` → `reports/eda.md`: exploration, PCA, KMeans team styles, and 6 hypotheses with a Holm correction. None pass.

## Odds API (The Odds API)
Set the key in your shell, never in the repo: `export ODDS_API_KEY=...`
- `python3 src/live_odds.py`: pulls current spreads and totals from every US book (2 credits) into `data/live_odds/`.
  `paper.py pick` pulls automatically when the key is set (`--no-pull` reuses the last pull). It prices games off the
  multi-book consensus and logs each bet at the **best available line and book**.
- `python3 src/odds_history.py 2025 2026`: Tuesday early-week spreads per week (paid plan only, 10 credits per week).
  These let us backtest betting early and measure CLV against the close.

## Research log
See **`reports/RESEARCH.md`** for every idea tested, the result, and the bugs found along the way.
New tools: `src/qb.py` (starting-QB ratings), `src/unit_grades.py` + `src/run_units.py` (unit grades),
`src/props_sim.py` (rushing-yards simulator; `calibrate` or `"J.Warren" PIT DEN -4.5`),
`src/props_backtest.py` (simulator vs real historical prop lines), `src/kalshi_plays.py` (Kalshi board, fee-adjusted).
