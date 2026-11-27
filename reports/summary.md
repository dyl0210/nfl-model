# Backtest summary

Configurations tried on DEV: **40** (Bonferroni applied in dev_grid.csv)

## DEV accuracy — margin (lower is better)
| model              |    mae |   rmse |
|:-------------------|-------:|-------:|
| spread_line        | 10.237 | 13.251 |
| pred_elo_raw       | 10.556 | 13.578 |
| pred_elo_resid     | 10.248 | 13.246 |
| pred_epa_raw       | 10.545 | 13.615 |
| pred_epa_resid     | 10.284 | 13.291 |
| pred_epa_elo_raw   | 10.504 | 13.517 |
| pred_epa_elo_resid | 10.287 | 13.283 |

## DEV accuracy — totals
| model          |    mae |   rmse |
|:---------------|-------:|-------:|
| total_line     | 10.571 | 13.318 |
| pred_tot_raw   | 10.772 | 13.607 |
| pred_tot_resid | 10.596 | 13.319 |

## DEV best 10 configs by ROI (beware: selection bias)
| market   | model              |   thr |   bets |   win_pct |    roi |   roi_lo |   roi_hi |   p_vs_breakeven |   p_bonferroni |
|:---------|:-------------------|------:|-------:|----------:|-------:|---------:|---------:|-----------------:|---------------:|
| side     | pred_epa_resid     |   3   |     75 |    0.527  | 0.0414 |  -0.1609 |   0.2521 |           0.5249 |              1 |
| side     | pred_epa_elo_resid |   1.5 |    567 |    0.5279 | 0.0385 |  -0.0436 |   0.1181 |           0.4398 |              1 |
| total    | pred_tot_resid     |   2   |    489 |    0.5311 | 0.0341 |  -0.0526 |   0.118  |           0.3915 |              1 |
| side     | pred_elo_raw       |   2   |   1658 |    0.5226 | 0.021  |  -0.0236 |   0.0648 |           0.5476 |              1 |
| side     | pred_epa_elo_raw   |   3   |    951 |    0.5205 | 0.018  |  -0.0446 |   0.0782 |           0.5934 |              1 |
| side     | pred_elo_raw       |   3   |   1097 |    0.5191 | 0.0154 |  -0.0444 |   0.0741 |           0.6327 |              1 |
| side     | pred_elo_resid     |   1   |    358 |    0.5114 | 0.0149 |  -0.0773 |   0.1009 |           0.6988 |              1 |
| total    | pred_tot_resid     |   1.5 |   1087 |    0.5181 | 0.0105 |  -0.0458 |   0.0642 |           0.6563 |              1 |
| side     | pred_elo_raw       |   1.5 |   2038 |    0.5159 | 0.0087 |  -0.0329 |   0.0486 |           0.7668 |              1 |
| total    | pred_tot_raw       |   3   |   1039 |    0.5166 | 0.0082 |  -0.0515 |   0.0683 |           0.6889 |              1 |

## Chosen: sides `pred_elo_resid` thr 1.0; totals `pred_tot_resid` thr 2.0

## HOLDOUT accuracy — margin
| model              |   mae |   rmse |
|:-------------------|------:|-------:|
| spread_line        | 9.51  | 12.348 |
| pred_elo_raw       | 9.954 | 12.849 |
| pred_elo_resid     | 9.534 | 12.355 |
| pred_epa_raw       | 9.888 | 12.725 |
| pred_epa_resid     | 9.553 | 12.363 |
| pred_epa_elo_raw   | 9.905 | 12.715 |
| pred_epa_elo_resid | 9.581 | 12.38  |

## HOLDOUT accuracy — totals
| model          |    mae |   rmse |
|:---------------|-------:|-------:|
| total_line     | 10.243 | 13.066 |
| pred_tot_raw   | 10.59  | 13.428 |
| pred_tot_resid | 10.286 | 13.042 |

## HOLDOUT betting results
| model          |   thr |   bets |   win_pct |     roi |   roi_lo |   roi_hi |   p_vs_breakeven | market   |
|:---------------|------:|-------:|----------:|--------:|---------:|---------:|-----------------:|:---------|
| pred_elo_resid |     1 |     37 |    0.4054 | -0.2254 |  -0.5461 |   0.1318 |           0.9461 | side     |
| pred_tot_resid |     2 |     83 |    0.5181 | -0.0071 |  -0.1742 |   0.1727 |           0.5854 | total    |

## HOLDOUT sides by season
|      |   bets |   win_pct |    roi |   roi_lo |   roi_hi |   p_vs_breakeven |
|-----:|-------:|----------:|-------:|---------:|---------:|-----------------:|
| 2022 |     18 |     0.222 | -0.569 |   -1     |   -0.114 |            0.998 |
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
| pred_epa_raw       | 3213 |  0.2208 |
| pred_epa_resid     | 3213 |  0.2124 |
| pred_epa_elo_raw   | 3213 |  0.2185 |
| pred_epa_elo_resid | 3213 |  0.2121 |

## Win-prob Brier (HOLDOUT)
| model              |    n |   brier |
|:-------------------|-----:|--------:|
| market_moneyline   | 1302 |  0.2102 |
| spread_line        | 1302 |  0.211  |
| pred_elo_raw       | 1302 |  0.2222 |
| pred_elo_resid     | 1302 |  0.2106 |
| pred_epa_raw       | 1302 |  0.2209 |
| pred_epa_resid     | 1302 |  0.211  |
| pred_epa_elo_raw   | 1302 |  0.2194 |
| pred_epa_elo_resid | 1302 |  0.211  |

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
| home_fav>=7   |  241 |      0.553 | 10.114 |
| home_dog>=7   |   93 |      1.802 |  9.725 |
| early(wk<=4)  |  320 |      0.423 |  9.76  |
| late(wk>=13)  |  422 |      1.184 |  9.819 |
| qb_change_any |  307 |      1.337 | 10.333 |
| playoffs      |   52 |      2.882 | 10.469 |