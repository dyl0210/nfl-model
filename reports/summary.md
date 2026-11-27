# Backtest summary

Configurations tried on DEV: **40** (Bonferroni applied in dev_grid.csv)

## DEV accuracy — margin (lower is better)
| model              |    mae |   rmse |
|:-------------------|-------:|-------:|
| spread_line        | 10.237 | 13.251 |
| pred_elo_raw       | 10.556 | 13.578 |
| pred_elo_resid     | 10.246 | 13.245 |
| pred_epa_raw       | 10.545 | 13.615 |
| pred_epa_resid     | 10.283 | 13.29  |
| pred_epa_elo_raw   | 10.504 | 13.517 |
| pred_epa_elo_resid | 10.287 | 13.284 |

## DEV accuracy — totals
| model          |    mae |   rmse |
|:---------------|-------:|-------:|
| total_line     | 10.571 | 13.318 |
| pred_tot_raw   | 10.772 | 13.607 |
| pred_tot_resid | 10.569 | 13.31  |

## DEV best 10 configs by ROI (beware: selection bias)
| market   | model              |   thr |   bets |   win_pct |    roi |   roi_lo |   roi_hi |   p_vs_breakeven |   p_bonferroni |
|:---------|:-------------------|------:|-------:|----------:|-------:|---------:|---------:|-----------------:|---------------:|
| side     | pred_elo_resid     |   2   |      1 |    1      | 0.9804 |   0.9804 |   0.9804 |           0.5238 |              1 |
| side     | pred_elo_resid     |   1.5 |     72 |    0.5417 | 0.0761 |  -0.1536 |   0.2918 |           0.4272 |              1 |
| side     | pred_epa_elo_resid |   3   |     98 |    0.5258 | 0.0367 |  -0.1546 |   0.2217 |           0.5256 |              1 |
| side     | pred_epa_elo_resid |   2   |    333 |    0.5183 | 0.0211 |  -0.085  |   0.1304 |           0.6009 |              1 |
| side     | pred_elo_raw       |   2   |   1658 |    0.5226 | 0.021  |  -0.0236 |   0.0648 |           0.5476 |              1 |
| side     | pred_elo_resid     |   1   |    423 |    0.5145 | 0.0202 |  -0.0629 |   0.1028 |           0.666  |              1 |
| side     | pred_epa_elo_raw   |   3   |    951 |    0.5205 | 0.018  |  -0.0446 |   0.0782 |           0.5934 |              1 |
| side     | pred_elo_raw       |   3   |   1097 |    0.5191 | 0.0154 |  -0.0444 |   0.0741 |           0.6327 |              1 |
| side     | pred_epa_elo_resid |   1.5 |    637 |    0.5152 | 0.0144 |  -0.0573 |   0.0875 |           0.6812 |              1 |
| side     | pred_epa_resid     |   3   |     79 |    0.5128 | 0.0124 |  -0.1968 |   0.2215 |           0.6213 |              1 |

## Chosen: sides `pred_elo_resid` thr 1.0; totals `pred_tot_resid` thr 1.5

## HOLDOUT accuracy — margin
| model              |   mae |   rmse |
|:-------------------|------:|-------:|
| spread_line        | 9.51  | 12.348 |
| pred_elo_raw       | 9.954 | 12.849 |
| pred_elo_resid     | 9.536 | 12.365 |
| pred_epa_raw       | 9.888 | 12.725 |
| pred_epa_resid     | 9.555 | 12.372 |
| pred_epa_elo_raw   | 9.905 | 12.715 |
| pred_epa_elo_resid | 9.581 | 12.39  |

## HOLDOUT accuracy — totals
| model          |    mae |   rmse |
|:---------------|-------:|-------:|
| total_line     | 10.243 | 13.066 |
| pred_tot_raw   | 10.59  | 13.428 |
| pred_tot_resid | 10.264 | 13.079 |

## HOLDOUT betting results
| model          |   thr |   bets |   win_pct |     roi |   roi_lo |   roi_hi |   p_vs_breakeven | market   |
|:---------------|------:|-------:|----------:|--------:|---------:|---------:|-----------------:|:---------|
| pred_elo_resid |   1   |     79 |    0.3636 | -0.2964 |  -0.545  |  -0.0708 |           0.9984 | side     |
| pred_tot_resid |   1.5 |    117 |    0.5    | -0.0418 |  -0.2043 |   0.1343 |           0.728  | total    |

## HOLDOUT sides by season
|      |   bets |   win_pct |    roi |   roi_lo |   roi_hi |   p_vs_breakeven |
|-----:|-------:|----------:|-------:|---------:|---------:|-----------------:|
| 2022 |     22 |     0.318 | -0.375 |   -0.796 |    0.068 |            0.985 |
| 2023 |     18 |     0.438 | -0.151 |   -0.636 |    0.257 |            0.827 |
| 2024 |      7 |     0.429 | -0.184 |   -1     |    0.664 |            0.811 |
| 2025 |     24 |     0.25  | -0.526 |   -0.899 |   -0.234 |            0.998 |
| 2026 |      8 |     0.625 |  0.182 |   -0.694 |    0.735 |            0.416 |

## Win-prob Brier (DEV)
| model              |    n |   brier |
|:-------------------|-----:|--------:|
| market_moneyline   | 3213 |  0.2115 |
| spread_line        | 3213 |  0.2121 |
| pred_elo_raw       | 3213 |  0.2202 |
| pred_elo_resid     | 3213 |  0.2116 |
| pred_epa_raw       | 3213 |  0.2208 |
| pred_epa_resid     | 3213 |  0.2125 |
| pred_epa_elo_raw   | 3213 |  0.2185 |
| pred_epa_elo_resid | 3213 |  0.2122 |

## Win-prob Brier (HOLDOUT)
| model              |    n |   brier |
|:-------------------|-----:|--------:|
| market_moneyline   | 1302 |  0.2102 |
| spread_line        | 1302 |  0.211  |
| pred_elo_raw       | 1302 |  0.2222 |
| pred_elo_resid     | 1302 |  0.2107 |
| pred_epa_raw       | 1302 |  0.2209 |
| pred_epa_resid     | 1302 |  0.211  |
| pred_epa_elo_raw   | 1302 |  0.2194 |
| pred_epa_elo_resid | 1302 |  0.2111 |

## Calibration (HOLDOUT, pred_elo_resid)
|             |   n |   pred |   actual |
|:------------|----:|-------:|---------:|
| (0.0, 0.2]  |  18 |  0.152 |    0.167 |
| (0.2, 0.35] | 159 |  0.286 |    0.252 |
| (0.35, 0.5] | 337 |  0.406 |    0.383 |
| (0.5, 0.65] | 439 |  0.579 |    0.615 |
| (0.65, 0.8] | 287 |  0.712 |    0.732 |
| (0.8, 1.0]  |  66 |  0.853 |    0.939 |

## Systematic bias by segment (HOLDOUT, pred_elo_resid; mean_err = actual - pred)
| segment       |    n |   mean_err |    mae |
|:--------------|-----:|-----------:|-------:|
| all           | 1306 |      0.758 |  9.536 |
| div           |  447 |      0.76  |  9.528 |
| non_div       |  859 |      0.757 |  9.54  |
| dome          |  414 |      0.201 |  9.74  |
| wind>=15      |   65 |      1.354 |  9.003 |
| home_fav>=7   |  241 |      0.739 | 10.103 |
| home_dog>=7   |   93 |      1.987 |  9.775 |
| early(wk<=4)  |  320 |      0.611 |  9.761 |
| late(wk>=13)  |  422 |      1.366 |  9.83  |
| qb_change_any |  307 |      1.522 | 10.346 |
| playoffs      |   52 |      3.064 | 10.51  |