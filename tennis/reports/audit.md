# Independent audit: tennis Elo vs Pinnacle backtest

Auditor scripts: `audit/` (a1–a3 data integrity, b1–b4 long-Elo leak/join, c1 Shin, d1–d3 CLV baselines, e1 Elo walkover sensitivity). `src/` and `data/` were not modified. Evaluation scripts were run in a sandbox copy (`audit/sandbox/`).

## Summary table

| # | Severity | Issue | Direction |
|---|---|---|---|
| 1 | **Critical** | Negative CLV is judged against 0. It should be judged against the zero-skill CLV at opening odds, which is −7.2% on average and −10% at the odds/levels Elo bets. Against that baseline, Elo bets have **+1.0 to +1.7 pts excess CLV** (CI excludes 0 in DEV and HOLD). | Hides a real effect (on line movement) |
| 2 | **Critical** | The headline numbers ("~−6% CLV, negative ROI") have no artifact behind them. `evaluate.py` crashes and `reports/summary.md` does not exist. `evaluate2.py` places 0 bets. | Results unverifiable |
| 3 | Major | Long-Elo look-ahead leak: in 3,808 odds matches (3,166 in the long-Elo eval set), the rating includes the match's own result and the later rounds | Fake edge (small in aggregate) |
| 4 | Major | 2026 walkovers are coded `w/o`, and the regex does not match that. 1,157 walkovers update Elo, and 177 HOLD matches that should be void are graded. Before 2026, every empty score (18–30% of rows per year) is treated as a walkover. | Inconsistent DEV/HOLD regime |
| 5 | Major | The Sackmann archive ends 2026-06-02, so 22% of HOLD long-Elo rows use ratings up to 6 months old. In those rows, r with line movement drops from 0.119 to 0.074. | Hides edge, and explains part of the DEV→HOLD "decay" |
| 6 | Major | Absolute CLV of longshot-heavy strategies mostly reflects the de-vig method: zero-skill CLV at odds >6 is −20% under Shin vs −6.5% proportional | Misleading magnitude |
| 7 | Minor | Rows without odds are winner-first (p1 wins 75%). This contradicts the docstring, though it is harmless to Elo and to the evaluated set. | — |
| 8 | Minor | Name join: 96.6% of player slots matched. 2.5% of matches involve a normalized name that is ambiguous in Sackmann (namesakes merged). | Noise |
| 9 | Minor | Multiple testing and forking paths: thresholds and minimum-bet rules changed between evaluate and evaluate2. The by-tier HOLD tables are many looks. Naive t-stats ignore same-day clustering. | Fake edge risk (results are negative, so low impact) |
| 10 | Minor | The Elo grid optimum is on the boundary (w = 0.3 is the grid minimum). The summary text hard-codes w. The one row with `o2_close` NaN is not filtered in evaluate.py. 2021 has no closing odds, yet the EDA says "2021–2026". | Cosmetic / under-tuned Elo |

---

## 1. Data integrity

**p1/p2 order.** Across all played rows p1 wins 63.5%, so the file is NOT order-neutral overall. The split matters:
- **Rows with odds** (the evaluated set): p1 wins **50.74%**, mean proportional open prob for p1 is 50.86%, and p1 is the opening favourite 51.4% of the time. There is no ordering bias in anything scored. ✔
- **Rows without odds** (244k, mostly ITF): p1 wins **75.1%** (83.6% in 2021). These are effectively winner-first. This does not bias Elo, because the update is antisymmetric and only `p(p1)` is stored. However, the `data.py` docstring ("NOT winner-first, so no ordering leak") is false for half the file. Any future use of those rows as labelled examples (e.g. tuning on all rows) would leak. **Severity minor. Fix:** randomize p1/p2 at load time (swap odds and ids) or assert balance.

**Opening vs closing labels.** These look correct. In every year, closing log-loss is lower than opening (2022: 0.5672→0.5616, …, 2026: 0.5579→0.5555). Margins fall from 6.05% (open) to 5.26% (close). Only 3.3% of rows have identical open and close prices. There are no negative or absurd margins and no odds ≤ 1. Extreme moves (>0.3) are rare (39 matches). ✔

**Duplicates.** There are 480,559 raw rows and 480,559 unique `match_id`. There are no duplicates. ✔ Only 3 rows have a `winner_id` that is neither p1 nor p2.

**Walkovers (major, issue 4).**
- `walkover` is triggered only by an **empty score**, never by an explicit marker: the regex `w\.?o|walkover|forfait` matches 0 rows. 2026 encodes walkovers as **`w/o`** (1,157 rows), and the regex misses the slash. As a result, all 2026 walkovers are treated as played. They update the 2021+ Elo, and **177 of them have open+close odds and enter HOLD evaluation**, graded as wins or losses when they should be void.
- Conversely, the empty-score share is 30.5% / 26.4% / 25.0% / 29.5% / 18.2% / **0.0%** for 2021–2026. That is 102k rows, 86k of them ITF without odds, all skipped by Elo. Of these, 2,754 have open+close odds and are excluded from evaluation. Some are real matches: 272 have a recorded duration (median 98 min). The data regime therefore differs between DEV and HOLD.
- Impact on Elo is small but not zero. Swapping the treatment (count empty scores, skip `w/o`) changes Elo log-loss as follows: DEV 0.6368→0.6408, HOLD 0.6127→0.6103 (`audit/e1_elo_wo.py`).
- **Fix:** add `|w/o` to the regex (or match `s.str.contains("w/o", regex=False)`). Treat empty score as "unknown" rather than walkover. For example, keep it if `minutes` is present or the match has closing odds and no later evidence of withdrawal, and report the sensitivity.

**Date ordering / 2021+ Elo leak.** No leak was found. The sort is by full timestamp then `match_id`. Midnight (date-only) timestamps occur in 45% of no-odds rows but only 1.9% of odds rows. I checked every player-tournament sequence for "player appears again after a processed loss". There are 6,812 cases, and they are almost all lucky losers (qualifying-final loss → R1: 5,116), Davis Cup ties, and round-robin events, not mis-ordering (`audit/a2_order.py`, `a3_order2.py`). Each prediction uses ratings before the update. ✔ `tournament_id` is per edition (median span 7 days), so the long-Elo `start` is well defined.

## 2. Long-Elo leak and name join

**Leak (major, issue 3).** `lookup` itself is correct: it uses the last Sackmann entry with date strictly before `start`. The problem is that `start` = the Valuebet tournament's *first recorded day*. Valuebet often starts recording a day or two after Monday, while Sackmann dates the whole event on Monday. In that case the entire event, including **the match's own result and all later rounds**, is fed into the "pre-match" rating.
- I joined each Valuebet odds match to the same winner/loser pair in the same Sackmann event (name-token match, within 6 days). **3,808 of 135,945 joined matches (2.8%) leak.** The gap is 1 day in 3,077 of them and 2 days in 559. By level: ITF 1,971, Challenger 1,532, Masters 191, Main tour 89. Examples: W25 Redding 2022 (Sackmann 10-03, VB start 10-04), Makarska 2024, Karlsruhe 2022, Indian Wells 2022 qualifying.
- The signature is unmistakable. On the 3,166 leaky rows in the eval set, long-Elo log-loss is **0.541 vs 0.598 for the opening line**, and corr(lelo−open, y−open) = **+0.40**. On clean rows the figures are 0.621 and −0.008.
- The aggregate effect is small: DEV corr(lelo−open, move) is 0.1339 with the leak and 0.1333 without. However, any per-tier or high-threshold slice can be dominated by these rows.
- **Fix:** set `before = min(VB start, Sackmann tourney_date of the matching event)`, or exclude Sackmann tournaments dated within 7 days before `start` whose name or players match. Add an assertion test: a match must never be in its own lookup history.

**Name join (minor, issue 8).** 96.6% of player slots in odds matches find a Sackmann key. The gender prefix prevents ATP/WTA mix-ups: no unmatched player is found under the other tour. 277 normalized Sackmann keys map to more than one Sackmann `player_id`. For example, `atp:adriancontreras` is two different players, from 2007 and 2021. These ambiguous keys touch **1.25% of slots and 2.5% of matches**. In those matches a new player inherits a namesake's rating and career count, which also passes the `ln≥20` filter. One Valuebet key (`wta:eunjilee`) is shared by two Valuebet ids. Reordered or hyphenated names recover only 4 more players. Mis-matching is therefore not a large share. **Fix:** join on Sackmann `player_id` via a name→id map that is checked by date overlap, and drop keys with more than one id that are active in the same period.

**Stale ratings (major, issue 5).** Sackmann files end 2026-05-25 (tour) and 2026-06-02 (qual/ITF). **20,462 of 91,428 HOLD long-Elo rows (22%)** are after that date and use ratings up to 6 months old. corr(lelo−open, move) is 0.119 on fresh HOLD rows vs **0.074 on stale rows**, so the reported "decay" from DEV 0.133 to HOLD 0.080 is partly an artifact. **Fix:** truncate HOLD at the end of Sackmann coverage, or report the fresh subset.

## 3. Shin implementation

The implementation is correct. I compared it with a `brentq` reference on 3,000 matches: the maximum absolute difference is **1.9e-13**. z ranges from 0.016 to 0.090, well inside the bisection bound of 0.4. It gives sensible edge cases: (2,2)→0.5, (1.01,25)→0.975, and NaN in → NaN out. Shin moves favourites up relative to proportional by 0.85 pts on average, as expected. Only 1 row produces NaN (`o2_close` missing). `evaluate.py` filters only `o1_close.notna()`, so that row can reach `bets` as a NaN CLV, which pandas silently skips. ✔ (trivial)

## 4. CLV definition and the zero-skill baseline (critical, issue 1)

The definition `fair_close(side) × open_odds − 1` is correct as "EV if the close is the truth". The problem is the benchmark, not the formula.

**A zero-skill bettor at opening odds** (every side of every match, 2022–26) gets:
- **mean CLV −7.2% (Shin)** or −5.7% (proportional), and ROI −7.7%.
- By odds band (Shin): −4.0% at 1.0–1.3, −6.5% at 2.0–2.5, −9.7% at 3–4, −13.6% at 4–6, −20.0% at 6–10, −28.7% above 10 (`audit/baseline_by_odds.csv`).
- By level (HOLD): −4.0% on the Main tour/Masters, up to −9.0% at WTA ITF.

A "−6% CLV" is therefore *better* than random, not worse. Elo-gap bets concentrate on longshots and low tiers (mean odds 3.5–4.6), where the zero-skill CLV is around −10%.

**Excess CLV vs a matched baseline.** I matched on period × gender × level × 40 log-odds bins, with 95% CIs from a day-clustered bootstrap (`audit/d3_roi_excess.py`). EV ≥ 5% at opening odds:

| signal | period | bets | CLV | zero-skill CLV | **excess CLV** | ROI | zero-skill ROI | **excess ROI** |
|---|---|---|---|---|---|---|---|---|
| 2021+ Elo | DEV | 49,755 | −9.77% | −10.76% | **+0.98 [+0.84,+1.13]** | −12.66% | −12.55% | −0.11 [−1.35,+1.06] |
| 2021+ Elo | HOLD | 72,419 | −8.99% | −9.95% | **+0.97 [+0.86,+1.08]** | −10.79% | −11.06% | +0.28 [−0.96,+1.52] |
| long Elo (leak removed) | DEV | 27,423 | −7.30% | −9.03% | **+1.73 [+1.56,+1.88]** | −10.53% | −10.00% | −0.53 [−1.87,+1.07] |
| long Elo (leak removed) | HOLD | 49,213 | −7.15% | −8.22% | **+1.07 [+0.93,+1.22]** | −9.76% | −8.98% | −0.78 [−1.88,+0.38] |

**Interpretation.**
- Elo *does* predict line movement, robustly and out of sample, by about 1–1.7 pts of CLV over a no-skill bettor at the same prices. The project reports this as "negative CLV" because it compares against 0.
- That movement does not convert into outcomes: excess ROI is about 0 ± 1.2 pts. Regressions agree. corr(e, close−open) is +0.10 to +0.15. corr(e, y−open) is about 0 (−0.008 to +0.002). corr(e, y−close) is **negative** (−0.009 to −0.020; slope −0.04 to −0.11). The closing line over-adjusts toward Elo-type information, possibly ratings-driven flow.
- So, for this particular signal, **CLV vs the Pinnacle close is a misleading yardstick in both directions**. Raw CLV says "worse than nothing", while excess CLV says "beats the market". Outcome-based excess ROI and log-loss say "no edge".
- **Fix:** always report CLV and ROI net of a matched zero-skill baseline, or equivalently regress move and outcome residuals on the model edge. Do not use "positive CLV" alone as validation for rating-based signals in this market.

## 5. Reproducibility, selection and other issues

**Headline not reproducible (critical, issue 2).**
- `evaluate.py` raises `IndexError` at `cand...iloc[0]`. The fitted blend (coefs ≈ [1.02, 0.07, −0.02]) produces only 1 DEV bet at any threshold, so no threshold has ≥1000 bets. `reports/summary.md` and `holdout_bets.csv` therefore do not exist.
- `evaluate2.py` produces **0 DEV bets** at every threshold, and its HOLD betting section is never run.
- The headline "~−6% CLV, negative ROI" therefore corresponds to no committed code path. It most likely came from raw-Elo bets, which no protocol pre-specified.
- Zero blend bets is structural, not evidence: an L2 logistic regression that puts weight ≈1 on the opening line cannot clear a 2%+ EV hurdle on top of a 3–7% margin.
- **Fix:** make the scripts run end to end and regenerate every report from code. State explicitly which strategy produced each headline number.

**Multiple testing / forking paths (minor, issue 9).**
- The protocol is labelled "pre-registered", yet evaluate2 changed the threshold grid (0.01–0.08) and the minimum bet count (1000→300) after evaluate.py.
- The by-tier HOLD tables give 10+ looks at the holdout.
- The reported t-stats and `p_roi` assume independent bets, but bets cluster by day and tournament. My day-clustered bootstrap is used above.
- The negative conclusion is not threatened by any of this. Any positive tier-level finding would need correction.

**Tuning (minor, issue 10).**
- The best w = 0.3 is the grid edge, so the optimum may be lower. That would understate Elo slightly (it hides edge).
- The summary text hard-codes "surface weight 0.3" and `k0` from `d.attrs`, which is never set.
- 2021 has **no closing odds at all**, and very few opening odds, so the EDA's "2021–2026" refers in practice to 2022–2026.

**Robustness check.** Shin vs proportional (issue 6, major for interpretation): the same longshot bet looks about 3× worse under Shin. Absolute CLV levels are therefore not comparable across strategies with different odds profiles unless they are baseline-matched.

## Verdict

The data are mostly sound. There are no duplicates, open and close are correctly labelled, the evaluated rows have no p1/p2 bias, the 2021+ Elo has no ordering leak, and Shin is implemented correctly. The core negative conclusion survives: Elo adds no outcome information beyond Pinnacle's opening line (log-loss gain about 0), and betting Elo disagreements at opening prices has ROI indistinguishable from a zero-skill bettor (excess ROI 0 ± 1.2 pts), i.e. no betting edge. However, the stated reasoning is wrong in an important way. The "~−6% CLV" is not evidence that Elo fails to predict movement. A random bettor at the same opening prices gets −8% to −11% CLV, so Elo bets beat the close-implied baseline by +1.0 to +1.7 pts, consistently in DEV and HOLD, with the leak removed. Elo predicts line movement, but the close over-reacts toward it, so CLV is a misleading validation metric for this signal. Separately, the headline numbers come from code that crashes or places zero bets. The long-Elo join leaks the match's own result in about 2% of matches. 2026 walkovers are graded as played. 22% of HOLD long-Elo rows use 6-month-stale ratings. None of these flips "no profitable edge", but all must be fixed before any refined strategy (e.g. "fade Elo-driven moves at the close", suggested by the negative corr(e, y−close)) is tested.
