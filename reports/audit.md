# Adversarial audit: NFL sides/totals model

Scope: `src/fetch.py`, `src/features.py`, `src/backtest.py`, `src/run.py` and the outputs in `reports/`. I did not modify `src/` or `data/`. The audit scripts are in `audit/` and each one can be re-run:

| script | purpose |
|---|---|
| `audit/leak_test.py` | Perturbs one game's score, play-by-play stats and QB id, rebuilds the features in `audit/tmpdata`, and diffs the result against the unperturbed build |
| `audit/grade_check.py` | Re-grades all 236 holdout bets directly from `data/games.csv` |
| `audit/totals_test.py` | Compares the totals model with trivial baselines and runs DM tests |
| `audit/totals_probe.py` | Breaks down where the totals signal comes from (wind, relocated teams, feature-by-feature) |
| `audit/sides_test.py` | Sides: DM test, what the residual model learns, which bets it makes |
| `audit/null_grid.py` | Null distribution of the best ROI in the DEV grid |

## Headline

The holdout loses on both markets: sides −19.2% ROI on 38 bets, totals −6.7% on 198 bets. Neither point forecast beats the closing line in a significant way.

- Sides: the model's RMSE is effectively the same as the closing spread. It goes from 13.251 to 13.246 in DEV and from 12.348 to 12.355 in HOLD. The DM tests give p = 0.62 (DEV) and p = 0.59 (HOLD).
- Totals: the RMSE edge of the full EPA model is not significant against the closing total (DM p = 0.40 DEV, 0.37 HOLD). In HOLD, most of the edge is matched by an intercept-only baseline.
- The part of the totals edge that is reproducible comes from `wind`. That is the wind recorded at the game, not a pre-game forecast.

---

## Issues

### 1. [CRITICAL] Relocated franchises: the EPA ratings of OAK, SD and STL are never updated
- **Evidence:** `games.csv` uses the historical codes OAK, SD and STL, while the play-by-play `posteam` uses LV, LAC and LA for every season. That leaves 542 played (game, team) keys with no `team_games` row: OAK 2006–19, SD 2006–16, STL 2006–15. For those teams:
  - `h_off_*` / `a_off_*` stay at **0.0 for the whole season**. Example: OAK 2015, where `h_off_epa` = 0.0 in every week.
  - Their opponents' defensive ratings skip those games.
- **Scale:** 353 of 3,224 DEV games (10.9%) have corrupted EPA features.
- **Knock-on effect on Elo:** the franchise moves also reset Elo. LA starts at 1500 in 2016, LAC in 2017 and LV in 2020, and the old franchise's Elo is left unused.
- **Fix:** map the team codes (`OAK→LV`, `SD→LAC`, `STL→LA`, or the reverse) in `fetch.py`/`features.py` before joining. Then assert that every played game has two `team_games` rows.

### 2. [MAJOR] The totals "information" is actual game-time wind plus a level effect, not team strength
- **Univariate tests** of each totals feature against the market residual (total − closing total), with SEs clustered by season-week:
  - `wind` is the only strong, stable predictor: −0.95 pts per SD in DEV (p < 1e-4) and −0.86 in HOLD (p = 0.015).
  - Every EPA `sum_*` feature has p > 0.14 in both periods.
- **Context-only model** (`dome`, `wind`, `div` only):
  - RMSE is *lower* than the full model: 13.279 vs 13.292 in DEV, 13.018 vs 13.033 in HOLD.
  - When both edges go into one regression, the full model's edge adds nothing (DEV coef 0.15, p = 0.63; HOLD −0.04, p = 0.94).
- **Why the wind result is look-ahead:** nflverse `wind` is weather recorded at the game, not the forecast available when the line closed. Its missingness backs this up. The outdoor-game wind NaN share is about 1–5% in 2010–21, but 46% in 2022, 21% in 2023 and 78% in 2026; recent games have not been back-filled yet. Missing values are silently set to 8 mph, so the one useful feature is also weakest in HOLD.
- **Fix:** use archived pre-kickoff forecasts, or drop `wind`. Raise an error on missing weather instead of imputing 8 mph.

### 3. [MAJOR] The totals RMSE gain is mostly an intercept, and its DM test is not significant
- **The bias the model removes:** the closing total is biased low on average. Total − line has mean +0.44 in DEV and +0.82 in HOLD, but the DEV median is 0, so the error is right-skewed.

| | DEV RMSE | HOLD RMSE |
|---|---|---|
| closing total | 13.318 | 13.066 |
| line + mean past residual (`b_int`) | 13.319 | 13.042 |
| line + season-to-date mean residual, shrunk (`b_std`) | 13.333 | 13.072 |
| `pred_tot_resid` | 13.292 | 13.033 |

- **What the intercept explains:** in HOLD, `b_int` alone gives 73% of the model's RMSE gain (0.024 of 0.033).
- **DM tests** (squared-error difference, SEs clustered by season-week):

| comparison | DEV p | HOLD p |
|---|---|---|
| model vs closing total | 0.40 | 0.37 |
| model vs `b_int` | 0.29 | 0.78 |
| model vs `b_std` | 0.16 | 0.35 |
| context-only model vs closing total | 0.13 | — |

- **Verdict on the totals claim:** the "lower RMSE in DEV and HOLD" is not distinguishable from noise.
- **How the level effect turns into bets:** the residual model fits the mean, but bets are decided by the median. The mean edge is +0.94 points (DEV), so 89% of |edge| ≥ 2 bets are overs in DEV and 91% in HOLD (180 of 198).
- **Always betting over loses:** 49.7% wins, −3.2% ROI in DEV; −4.9% in HOLD.
- **Fix:** benchmark against `b_int`/`b_std` and not only the raw line. For bets, fit a median or classification target, P(over).

### 4. [MAJOR] The sides "edge" is a fade-the-big-favourite tilt, and its significance is not credible
- **What the bets look like:** `pred_elo_resid` is a ridge fit of (result − spread) on `elo_diff`. Its edge correlates +0.80 with `spread_line`. At thr = 1:
  - DEV: 303 of 358 bets are on the away side, the mean |spread| is 7.9 against 5.3 overall, and 57% of games have |spread| ≥ 7.
  - HOLD: 33 of 38 bets are away and 76% of games have |spread| ≥ 7.
- **Why that is not information:** the model learns an intercept of −0.72 (trained on seasons before 2010), against a realised home ATS residual of −0.13 in DEV and +0.43 in HOLD.
- **Fragile volume:** the edge SD shrinks from 0.58 to 0.44, so the same threshold gives 358 bets over 12 DEV seasons but only 38 over 5 HOLD seasons.
- **No accuracy advantage:** RMSE does not differ from the market (DM p = 0.62 / 0.59).
- **Fix:** treat the sides model as having no edge. Any future sides model should be checked for spread-bucket and home/away tilt before it is graded.

### 5. [MAJOR] Selection and multiple testing: the holdout is mechanically clean but has been widely seen, and the 40-config count understates the search
- **What is clean:** the selection rule in `run.py` uses DEV only:
  - model = lowest DEV RMSE;
  - threshold = best DEV ROI among configurations with ≥ 300 bets;
  - HOLD is graded only for the chosen configuration.
- **Problem 1, the holdout has been seen:** `summary.md` prints HOLD accuracy, Brier score, calibration and bias for **all** models. The "totals beats the close in HOLD" observation is exactly this kind of post-hoc reading. The HOLD period cannot serve as a fresh test again.
- **Problem 2, the rule barely selects anything:** for sides the RMSE ranking is decided by 0.005 points. Only thr ∈ {0, 1} has ≥ 300 bets, so the "fixed" rule amounts to choosing thr = 1 on ROI.
- **Problem 3, uncounted choices:** "40 configurations" leaves out free choices made by hand (Elo K/HFA/carryover, EW half-life 6, ridge α 50/1, the threshold grid, the garbage-time filter, the feature lists). There is no timestamped pre-registration or version history to confirm the protocol came before the results.
- **Problem 4, no feature ablation:** nobody tested whether the EPA features add anything. In totals they do not (see issue 2).
- **Null test:** I randomised bet direction while keeping the same bet selection. The best ROI in the DEV grid (≥ 50 bets) has a null median of 6.7% and a 95th percentile of 21.8%. The observed best, 12.65%, gives **p = 0.22**, so the top of the DEV leaderboard is consistent with chance.
- **Fix:** freeze code and configuration in version control before scoring. Report HOLD for the chosen configuration only. Count every tuned hyperparameter. Use a reality-check or SPA-style test across the grid instead of Bonferroni.

### 6. [MINOR] QB-change flag uses the game's actual starter
- **Evidence:** the perturbation test changed the game's own `home_qb_id`, and that game's own `h_qb_change` flipped. No other feature in its own row, and nothing in earlier rows, changed when I perturbed its score, its play-by-play EPA or its result. This was run on two games, 2015 and 2021.
- **Why it is only minor:** the starter is usually known before kickoff (and the closing line has already priced it), but late scratches exist. nflverse also fills in projected QB ids for 26 unplayed 2026 games, so the definition is inconsistent.
- **Impact:** the flag is not used by the chosen sides model. It is used in the EPA models.
- **Fix:** use the QB listed before the game (depth chart or inactives), or accept the flag as information known only at kickoff and say so.

### 7. [MINOR] The exponentially weighted ratings start at 0 with no bias correction
- **Evidence:** `sum_sr` rises mechanically through the season, from 0.81 in weeks 1–2 to 1.48 in weeks 13+, because success rate is about 0.45 but the ratings start at 0. The rating levels therefore mix "time in season" with team quality.
- **Fix:** normalise with `1 − (1 − α)^n`, or centre the stats on the league mean.

### 8. [MINOR] Statistics details
- **Binomial test:** it uses a fixed 0.5238 break-even whatever the actual odds, and it assumes independent bets.
- **Small-sample intervals:** the week-block bootstrap is reasonable for the pooled results, but meaningless for seasons with 3–7 bets. 2026 shows a CI of [0.901, 0.911] from 3 bets. Drop the per-season CIs when there are fewer than about 30 bets.
- **Calibration:** ties are counted as home losses (trivial effect).

### 9. [MINOR] Market realism
- **Zero CLV by construction:** bets are graded at the closing line, so closing-line value is zero by construction. There is no evidence that the bets were placeable at those numbers, and no single-book juice history.
- **Missing odds default to −110:** checked, and there is **no impact**. Spread and total odds are complete for played games from 2010 to 2026. The missing values (2006, 2008, 2009, and unplayed 2026 games) only reach training rows or never reach grading.
- **Neutral sites:** 3–9 per season, with home-field advantage correctly removed from Elo. The effect is negligible.
- **2026 is partial:** 167 of 272 games, through week 12. It contributes 3 side bets, and its outdoor wind is 78% missing.

### 10. [OK] Checks that passed
- **No outcome leakage:** perturbing a game's score (+40), its EPA stats (+1.0) and its result leaves that game's own features and all earlier rows **unchanged**. Later rows do change, as they should.
- **No same-day ordering problem:** no team appears twice on the same date, so updates within a day cannot leak.
- **Season rollover** happens before the first game of each season.
- **No train/test leakage in fitting:** the StandardScaler and Ridge are fit inside a pipeline on seasons before the test season only.
- **Grading is correct:** I re-graded all 236 holdout bets directly from `games.csv` (score → margin, against the line and the listed odds) and found **0 mismatches**.
  - Sign convention: `spread_line` > 0 means the home team is favoured, and the home side covers when `result > spread_line`.
  - Overs win when `total > total_line`.
  - Pushes return 0. There was one push, in totals.
  - Payouts are correct for both + and − odds.
  - Examples: `2022_08_TEN_HOU` away (TEN) at line −1, final 17–10, +0.935 at −107. `2025_12_SEA_TEN` away at −12.5, lost by 6 → −1. `2022_17_LA_LAC` over 41.5, final 41 → −1. `2024_19_LAC_HOU` over 41.5, final 44 → +0.893 at −112.

---

## Verdict

There is no evidence of a betting edge. The chosen sides model is a ridge regression on Elo minus the spread. Its accuracy is indistinguishable from the closing spread (DM p ≈ 0.6 in both periods). Its bets amount to fading big home favourites, and it lost 19% on 38 holdout bets. The totals model's small RMSE advantage over the closing total is not significant (DM p = 0.40 DEV, 0.37 HOLD). Most of it is an intercept in HOLD, and the reproducible part comes from game-time measured wind, which was not available when the line closed. The EPA team-strength features add nothing once wind, dome and division are controlled for. Because the model fits the mean of a skewed residual, it mostly bets overs, and it lost 6.7% on 198 holdout bets. The best DEV configurations sit inside the null distribution of a 40-config search (p = 0.22). Separately, a data-join bug leaves the EPA ratings of three relocated franchises at zero for 11% of DEV games. Every conclusion drawn from the EPA models has to be re-checked after that fix, though nothing found here suggests the fix would produce an edge.
