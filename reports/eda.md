# Exploratory analysis & unsupervised learning
5598 completed games 2006-2026 with closing lines. `miss` = actual home margin − closing spread (positive = home beat the line). Segment p-values in Part B are **unadjusted** — with this many slices some will look significant by chance; Part D is where they get tested.

## A1. Margin key numbers (share of all games)

|       |   1.0 |   2.0 |   3.0 |   4.0 |   6.0 |   7.0 |   10.0 |   14.0 |   17.0 |
|:------|------:|------:|------:|------:|------:|------:|-------:|-------:|-------:|
| share | 0.041 | 0.043 | 0.147 | 0.051 | 0.064 | 0.089 |  0.052 |  0.049 |  0.035 |

3 and 7 dominate — half-point moves across them are worth far more than elsewhere, so a linear model's point edge is not a probability edge. Our models ignore this.

## A2. How accurate is the market, by era?

| era   |   games |   spread_mae |   mean_miss |   home_win |   avg_spread |   total_mae |   over_rate |   avg_total |   avg_points |
|:------|--------:|-------------:|------------:|-----------:|-------------:|------------:|------------:|------------:|-------------:|
| 06-10 |    1335 |       10.93  |      -0.569 |      0.56  |        2.639 |      10.798 |       0.519 |      42.015 |       43.281 |
| 11-15 |    1335 |       10.487 |       0.195 |      0.571 |        2.42  |      10.442 |       0.494 |      44.987 |       45.574 |
| 16-20 |    1337 |        9.793 |      -0.39  |      0.552 |        1.972 |      10.571 |       0.495 |      45.978 |       46.227 |
| 21-26 |    1591 |        9.717 |       0.377 |      0.541 |        1.691 |      10.344 |       0.489 |      44.715 |       45.306 |

Home-field advantage has shrunk (average spread and home win rate both fall over time); the market has tracked it. A model with a fixed home-field term would be stale — ours learns it from training seasons, which lag by construction.

## A3. Distribution of the line's miss

Spread miss: mean -0.07, median +0.0, sd 13.15, skew +0.09. Total miss: mean +0.67, median +0.0, sd 13.33, skew +0.32.
Totals misses are right-skewed (blowout shootouts), so a mean-fitting model drifts toward overs even though the median miss is ~0 — this is exactly the over bias the audit found.

## B1. Home cover rate by closing spread

| spread_bucket   |   games |   home_cover |   mean_miss |     p |
|:----------------|--------:|-------------:|------------:|------:|
| home dog 7+     |     415 |        0.554 |      -0.055 | 0.033 |
| home dog 4-7    |     672 |        0.485 |      -1.197 | 0.461 |
| home dog 1-3    |     913 |        0.487 |       0.508 | 0.458 |
| pick            |       5 |        0.6   |       5.4   | 1     |
| home fav 1-3    |    1446 |        0.47  |      -0.725 | 0.026 |
| home fav 4-7    |    1102 |        0.475 |       0.2   | 0.113 |
| home fav 7+     |    1045 |        0.498 |       0.713 | 0.925 |

## B2. By game context


**div**

|   div |   games |   home_cover |   mean_miss |     p |
|------:|--------:|-------------:|------------:|------:|
|     0 |    3593 |        0.495 |       0.115 | 0.532 |
|     1 |    2005 |        0.474 |      -0.415 | 0.024 |

**short_rest**

| short_rest    |   games |   home_cover |   mean_miss |     p |
|:--------------|--------:|-------------:|------------:|------:|
| even          |    4407 |        0.489 |      -0.008 | 0.147 |
| home rest +3+ |     579 |        0.493 |       0.225 | 0.768 |
| home rest -3+ |     612 |        0.471 |      -0.838 | 0.165 |

**slot**

| slot      |   games |   home_cover |   mean_miss |     p |
|:----------|--------:|-------------:|------------:|------:|
| day       |    4460 |        0.483 |      -0.137 | 0.026 |
| primetime |    1138 |        0.504 |       0.168 | 0.81  |

**season_part**

| season_part   |   games |   home_cover |   mean_miss |     p |
|:--------------|--------:|-------------:|------------:|------:|
| wk1-4         |    1319 |        0.489 |      -0.105 | 0.452 |
| wk5-9         |    1473 |        0.48  |      -0.305 | 0.14  |
| wk10-14       |    1535 |        0.483 |      -0.201 | 0.196 |
| wk15-18       |    1101 |        0.496 |       0.282 | 0.83  |
| post          |     170 |        0.515 |       0.974 | 0.758 |

**dome**

|   dome |   games |   home_cover |   mean_miss |     p |
|-------:|--------:|-------------:|------------:|------:|
|      0 |    4102 |        0.487 |      -0.015 | 0.117 |
|      1 |    1496 |        0.487 |      -0.239 | 0.322 |

**neutral**

|   neutral |   games |   home_cover |   mean_miss |     p |
|----------:|--------:|-------------:|------------:|------:|
|         0 |    5504 |        0.488 |      -0.064 | 0.074 |
|         1 |      94 |        0.462 |      -0.702 | 0.534 |

## B3. Totals: over rate by closing total and environment


**total_bucket**

| total_bucket   |   games |   over_rate |   mean_miss |     p |
|:---------------|--------:|------------:|------------:|------:|
| (0, 40]        |     964 |       0.527 |       1.274 | 0.1   |
| (40, 44]       |    1762 |       0.504 |       0.936 | 0.757 |
| (44, 48]       |    1721 |       0.487 |       0.292 | 0.289 |
| (48, 52]       |     769 |       0.482 |       0.306 | 0.348 |
| (52, 70]       |     303 |       0.485 |       0.436 | 0.646 |

**dome**

|   dome |   games |   over_rate |   mean_miss |     p |
|-------:|--------:|------------:|------------:|------:|
|      0 |    4041 |       0.491 |       0.397 | 0.271 |
|      1 |    1478 |       0.519 |       1.451 | 0.153 |

**cold**

| cold             |   games |   over_rate |   mean_miss |     p |
|:-----------------|--------:|------------:|------------:|------:|
| freezing outdoor |     278 |       0.54  |       1.18  | 0.208 |
| other            |    5241 |       0.496 |       0.652 | 0.619 |

**slot**

| slot      |   games |   over_rate |   mean_miss |     p |
|:----------|--------:|------------:|------------:|------:|
| day       |    4398 |       0.503 |       0.835 | 0.729 |
| primetime |    1121 |       0.483 |       0.066 | 0.256 |

**div**

|   div |   games |   over_rate |   mean_miss |     p |
|------:|--------:|------------:|------------:|------:|
|     0 |    3546 |       0.507 |       1.062 | 0.392 |
|     1 |    1973 |       0.483 |      -0.01  | 0.137 |

## B4. Which pre-game features correlate with the line's miss? (|r| ranked)

|                |   r_margin |   r_miss |   p_miss |
|:---------------|-----------:|---------:|---------:|
| elo_diff       |     0.3799 |   0.035  |   0.0087 |
| a_off_rush_epa |    -0.1463 |  -0.033  |   0.0134 |
| diff_rush_epa  |     0.2261 |   0.0321 |   0.0164 |
| diff_sr        |     0.3291 |   0.03   |   0.0246 |
| h_off_epa      |     0.2396 |   0.0299 |   0.0251 |
| h_off_sr       |     0.0953 |   0.0298 |   0.026  |
| h_off_epa_n    |     0.2393 |   0.0284 |   0.0337 |
| h_off_pass_epa |     0.2332 |   0.0283 |   0.0345 |
| diff_epa       |     0.3742 |   0.0274 |   0.0406 |
| h_def_epa      |    -0.1607 |  -0.0207 |   0.1221 |
| diff_epa_n     |     0.3576 |   0.0206 |   0.1236 |
| diff_pass_epa  |     0.3506 |   0.02   |   0.134  |

Features correlate strongly with the margin (r ≈ 0.3–0.4) but almost not at all with the *miss* (|r| < 0.05): the line already contains what these features know. That is the whole story of the backtest in one table.

## C1. PCA of pre-game matchup features

|               |   PC1 |   PC2 |   PC3 |   PC4 |   PC5 |
|:--------------|------:|------:|------:|------:|------:|
| elo_diff      |  0.42 | -0.01 |  0    |  0.01 | -0.14 |
| diff_epa      |  0.45 | -0.01 |  0    | -0    | -0.07 |
| diff_epa_n    |  0.44 | -0.01 | -0    |  0.01 | -0.09 |
| diff_sr       |  0.4  | -0.01 | -0    | -0.02 |  0.09 |
| diff_pass_epa |  0.42 | -0.01 |  0.01 | -0    | -0.39 |
| diff_rush_epa |  0.29 | -0.01 | -0.01 | -0    |  0.9  |
| sum_epa       |  0.02 |  0.66 | -0.12 | -0.01 |  0    |
| sum_sr        |  0.01 |  0.27 |  0.7  | -0.04 |  0.01 |
| sum_pass_epa  |  0.01 |  0.61 |  0.19 | -0.05 |  0    |
| sum_rush_epa  |  0.01 |  0.34 | -0.67 |  0.08 |  0    |
| rest_diff     |  0    |  0.02 |  0.09 |  0.99 |  0.01 |

|     |   explained_var |   r_with_spread |   r_with_miss |   r_with_total_miss |
|:----|----------------:|----------------:|--------------:|--------------------:|
| PC1 |           0.426 |           0.862 |        0.0303 |              0.0068 |
| PC2 |           0.202 |          -0.034 |       -0.0081 |             -0.0257 |
| PC3 |           0.108 |           0.015 |        0.0207 |              0.008  |
| PC4 |           0.091 |           0.068 |        0.0163 |              0.0056 |
| PC5 |           0.068 |          -0.075 |        0.0179 |             -0.0062 |

PC1 is 'which team is better' (it *is* the spread, r≈0.9); PC2 is 'how much offense is in this game' (tracks the total). No component carries information about the line's miss. (PCA here is fit on all games — fine for description, not used for prediction.)

## C2. KMeans team styles (from prior-season profile)

Chose k=3 by silhouette (0.222 — low; NFL team-seasons don't form crisp clusters).
|   style |   o_epa |   o_pass_epa |   o_rush_epa |   o_pass_rate |   o_sr |   d_epa |   d_pass_epa |   d_rush_epa |   teams |
|--------:|--------:|-------------:|-------------:|--------------:|-------:|--------:|-------------:|-------------:|--------:|
|       0 |  -0.038 |       -0.001 |       -0.086 |         0.587 |  0.411 |  -0.056 |       -0.023 |       -0.107 |     191 |
|       1 |   0.076 |        0.14  |       -0.013 |         0.596 |  0.466 |   0.005 |        0.04  |       -0.049 |     261 |
|       2 |  -0.059 |       -0.039 |       -0.095 |         0.628 |  0.411 |   0.054 |        0.117 |       -0.029 |     220 |

Recent examples per style: style 0: NYG 2026, PIT 2026, SEA 2026, TB 2026; style 1: KC 2026, LA 2026, NYJ 2026, SF 2026; style 2: NO 2026, PHI 2026, TEN 2026, WAS 2026

Style-matchup grid (9 cells, 5331 games). ANOVA of spread miss across cells: F=0.35, p=0.948; total miss: F=1.00, p=0.436.
|   h_style |    0 |     1 |     2 |
|----------:|-----:|------:|------:|
|         0 | 0.29 | -0.09 | -0.19 |
|         1 | 0.21 | -0.09 |  0.45 |
|         2 | 0.33 | -0.55 | -0.11 |

## D. Hypotheses from the exploration, tested walk-forward

Each rule is a fixed bet (no fitting except H6, which learns cell means from earlier seasons only). Holm correction across all 6 on DEV. A rule only 'passes' if DEV is significant after correction **and** HOLD is profitable.
| rule                           | period   |   bets |   win_pct |     roi |      p |   p_holm | passes   |
|:-------------------------------|:---------|-------:|----------:|--------:|-------:|---------:|:---------|
| H1 bet home dogs of 7+         | DEV      |    231 |    0.5195 | -0.0096 | 0.5786 |        1 | False    |
| H1 bet home dogs of 7+         | HOLD     |     89 |    0.6292 |  0.1909 | 0.0291 |        1 | False    |
| H2 bet road favourites         | DEV      |   1109 |    0.4959 | -0.0252 | 0.9704 |        1 | False    |
| H2 bet road favourites         | HOLD     |    499 |    0.505  | -0.0326 | 0.812  |        1 | False    |
| H3 bet under in totals 48+     | DEV      |    878 |    0.5    | -0.0242 | 0.9258 |        1 | False    |
| H3 bet under in totals 48+     | HOLD     |    266 |    0.5226 |  0.0065 | 0.541  |        1 | False    |
| H4 bet under in primetime      | DEV      |    649 |    0.5054 | -0.0084 | 0.836  |        1 | False    |
| H4 bet under in primetime      | HOLD     |    296 |    0.5439 |  0.0457 | 0.263  |        1 | False    |
| H5 bet home with 3+ extra rest | DEV      |    325 |    0.4862 | -0.0459 | 0.9213 |        1 | False    |
| H5 bet home with 3+ extra rest | HOLD     |    142 |    0.507  | -0.0286 | 0.686  |        1 | False    |
| H6 style-matchup cell means    | DEV      |    725 |    0.4841 | -0.0742 | 0.9852 |        1 | False    |
| H6 style-matchup cell means    | HOLD     |     55 |    0.4909 | -0.0596 | 0.7337 |        1 | False    |

## What the exploration says

1. **The market is the strongest feature.** Team-strength features explain the margin well (r ≈ 0.35)
   but explain almost nothing about where the line goes wrong (|r| ≤ 0.035). PCA shows it in one step: the
   main component *is* the spread (r = 0.86), and no component tracks the line's miss.
2. **Team "styles" don't exist in a useful form.** KMeans finds three loose groups (silhouette 0.22): good
   passing offense, poor rushing offense with good defense, and pass-heavy with bad pass defense. Style
   matchups don't explain line misses (ANOVA p = 0.95), and betting them lost money in both periods.
3. **Segments that look "significant" are noise.** A handful of slices show p < 0.05 unadjusted (home
   favourites of 1–3, division games, home dogs of 7+). None of the six pre-registered rules survives
   Holm correction on 2010–2021. Home dogs of 7+ went 56–33 (+19%) in 2022–26 after losing slightly
   over 2010–21. That's the kind of pattern that tempts people and then reverts.
4. **Two structural facts matter for modelling:**
   - Margins cluster on 3 and 7 (15% and 9% of games), so a point edge should be converted with a
     key-number-aware distribution, not a normal curve.
   - Total misses are right-skewed (mean +0.67, median 0), so a regression fit to the mean leans to
     overs. Totals models should fit the median (or use quantile/robust loss).
5. **Home-field advantage has shrunk** from a 2.6-point average spread (2006–10) to 1.7 (2021–26). Any
   model must learn home field from recent seasons, not a fixed constant.

**Implication:** public team-strength data can't beat the closing line. An edge, if one exists, would
come from timing (betting before news moves the line), which needs opening and midweek odds, or from
information the market prices slowly.
