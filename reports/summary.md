# Backtest summary

Configurations tried on DEV: **40** (Bonferroni applied in dev_grid.csv)

## DEV accuracy — margin (lower is better)
| model              |    mae |   rmse |
|:-------------------|-------:|-------:|
| spread_line        | 10.237 | 13.251 |
| pred_elo_raw       | 10.554 | 13.577 |
| pred_elo_resid     | 10.248 | 13.246 |
| pred_epa_raw       | 10.557 | 13.65  |
| pred_epa_resid     | 10.272 | 13.281 |
| pred_epa_elo_raw   | 10.512 | 13.525 |
| pred_epa_elo_resid | 10.279 | 13.273 |

## DEV accuracy — totals
| model          |    mae |   rmse |
|:---------------|-------:|-------:|
| total_line     | 10.571 | 13.318 |
| pred_tot_raw   | 10.777 | 13.6   |
| pred_tot_resid | 10.587 | 13.292 |

## DEV best 10 configs by ROI (beware: selection bias)
| market   | model              |   thr |   bets |   win_pct |    roi |   roi_lo |   roi_hi |   p_vs_breakeven |   p_bonferroni |
|:---------|:-------------------|------:|-------:|----------:|-------:|---------:|---------:|-----------------:|---------------:|
| side     | pred_epa_resid     |   3   |     56 |    0.5714 | 0.1265 |  -0.133  |   0.3701 |           0.2817 |              1 |
| total    | pred_tot_resid     |   3   |    184 |    0.5714 | 0.1073 |  -0.0292 |   0.2488 |           0.1125 |              1 |
| total    | pred_tot_resid     |   2   |    822 |    0.5567 | 0.0828 |   0.0167 |   0.1429 |           0.0328 |              1 |
| side     | pred_epa_resid     |   2   |    168 |    0.5422 | 0.0638 |  -0.0874 |   0.2083 |           0.3464 |              1 |
| total    | pred_tot_raw       |   3   |   1142 |    0.5409 | 0.0555 |  -0.0011 |   0.1122 |           0.1322 |              1 |
| total    | pred_tot_resid     |   1.5 |   1359 |    0.5409 | 0.053  |   0.0014 |   0.1018 |           0.1094 |              1 |
| side     | pred_epa_elo_raw   |   3   |   1010 |    0.529  | 0.0337 |  -0.0263 |   0.0939 |           0.3845 |              1 |
| side     | pred_elo_raw       |   2   |   1661 |    0.522  | 0.0198 |  -0.0252 |   0.0633 |           0.569  |              1 |
| side     | pred_epa_elo_resid |   2   |    250 |    0.5164 | 0.0165 |  -0.1093 |   0.1394 |           0.6166 |              1 |
| total    | pred_tot_resid     |   1   |   1927 |    0.5215 | 0.0162 |  -0.0269 |   0.0598 |           0.5884 |              1 |

## Chosen: sides `pred_elo_resid` thr 1.0; totals `pred_tot_resid` thr 2.0

## HOLDOUT accuracy — margin
| model              |   mae |   rmse |
|:-------------------|------:|-------:|
| spread_line        | 9.51  | 12.348 |
| pred_elo_raw       | 9.954 | 12.849 |
| pred_elo_resid     | 9.534 | 12.355 |
| pred_epa_raw       | 9.879 | 12.721 |
| pred_epa_resid     | 9.546 | 12.363 |
| pred_epa_elo_raw   | 9.911 | 12.723 |
| pred_epa_elo_resid | 9.576 | 12.38  |

## HOLDOUT accuracy — totals
| model          |    mae |   rmse |
|:---------------|-------:|-------:|
| total_line     | 10.243 | 13.066 |
| pred_tot_raw   | 10.578 | 13.407 |
| pred_tot_resid | 10.276 | 13.033 |

## HOLDOUT betting results
| model          |   thr |   bets |   win_pct |     roi |   roi_lo |   roi_hi |   p_vs_breakeven | market   |
|:---------------|------:|-------:|----------:|--------:|---------:|---------:|-----------------:|:---------|
| pred_elo_resid |     1 |     38 |    0.4211 | -0.1921 |  -0.496  |   0.1443 |           0.9238 | side     |
| pred_tot_resid |     2 |    198 |    0.4873 | -0.0667 |  -0.1941 |   0.0718 |           0.8636 | total    |

## HOLDOUT sides by season
|      |   bets |   win_pct |    roi |   roi_lo |   roi_hi |   p_vs_breakeven |
|-----:|-------:|----------:|-------:|---------:|---------:|-----------------:|
| 2022 |     19 |     0.263 | -0.484 |   -0.893 |   -0.077 |            0.995 |
| 2023 |      5 |     0.8   |  0.511 |   -0.252 |    0.901 |            0.219 |
| 2024 |      4 |     0.5   | -0.05  |   -1     |    0.901 |            0.722 |
| 2025 |      7 |     0.286 | -0.454 |   -1     |    0.278 |            0.952 |
| 2026 |      3 |     1     |  0.908 |    0.901 |    0.911 |            0.144 |

## Win-prob Brier (DEV)
| model              |    n |   brier |
|:-------------------|-----:|--------:|
| market_moneyline   | 3213 |  0.2115 |
| spread_line        | 3213 |  0.2121 |
| pred_elo_raw       | 3213 |  0.2202 |
| pred_elo_resid     | 3213 |  0.2116 |
| pred_epa_raw       | 3213 |  0.2215 |
| pred_epa_resid     | 3213 |  0.2122 |
| pred_epa_elo_raw   | 3213 |  0.2186 |
| pred_epa_elo_resid | 3213 |  0.2119 |

## Win-prob Brier (HOLDOUT)
| model              |    n |   brier |
|:-------------------|-----:|--------:|
| market_moneyline   | 1302 |  0.2102 |
| spread_line        | 1302 |  0.211  |
| pred_elo_raw       | 1302 |  0.2222 |
| pred_elo_resid     | 1302 |  0.2106 |
| pred_epa_raw       | 1302 |  0.2212 |
| pred_epa_resid     | 1302 |  0.2111 |
| pred_epa_elo_raw   | 1302 |  0.2197 |
| pred_epa_elo_resid | 1302 |  0.2111 |

## Calibration (HOLDOUT, pred_elo_resid)
|             |   n |   pred |   actual |
|:------------|----:|-------:|---------:|
| (0.0, 0.2]  |  18 |  0.155 |    0.167 |
| (0.2, 0.35] | 153 |  0.288 |    0.261 |
| (0.35, 0.5] | 343 |  0.41  |    0.376 |
| (0.5, 0.65] | 431 |  0.583 |    0.615 |
| (0.65, 0.8] | 293 |  0.714 |    0.73  |
| (0.8, 1.0]  |  68 |  0.855 |    0.926 |

## Systematic bias by segment (HOLDOUT, pred_elo_resid; mean_err = actual - pred)
| segment       |    n |   mean_err |    mae |
|:--------------|-----:|-----------:|-------:|
| all           | 1306 |      0.572 |  9.534 |
| div           |  447 |      0.575 |  9.533 |
| non_div       |  859 |      0.571 |  9.534 |
| dome          |  414 |      0.015 |  9.748 |
| wind>=15      |   65 |      1.17  |  8.967 |
| home_fav>=7   |  241 |      0.552 | 10.114 |
| home_dog>=7   |   93 |      1.804 |  9.726 |
| early(wk<=4)  |  320 |      0.423 |  9.76  |
| late(wk>=13)  |  422 |      1.184 |  9.819 |
| qb_change_any |  307 |      1.337 | 10.334 |
| playoffs      |   52 |      2.882 | 10.469 |