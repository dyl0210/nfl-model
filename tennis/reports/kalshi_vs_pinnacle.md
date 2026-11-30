# Kalshi tennis vs Pinnacle — backtest

Kalshi settled match markets with a pre-start price, joined to Pinnacle: 3,979 player-markets (3,979 matches), 2026-09-22 → 2026-11-30. Kalshi result agrees with Valuebet winner in 95.0% (disagreements dropped).

Tradeable pre-match quotes (bid>1c, ask<99c, spread<=5c): 3,737 of 3,780.

## Who's more accurate before the match?
| source     |   logloss |   brier |
|:-----------|----------:|--------:|
| mid        |   0.58127 | 0.20047 |
| fair_open  |   0.58286 | 0.2013  |
| fair_close |   0.57983 | 0.19992 |

Average |Kalshi mid − Pinnacle fair close| = 0.017; spread (ask−bid) averages 0.012.

## Kalshi favourite-longshot check (buy YES at the pre-match ask, after fee)
| band       |   n |    ask |    won |   roi_buy_yes |
|:-----------|----:|-------:|-------:|--------------:|
| (0.0, 0.1] | 140 | 0.0701 | 0.0214 |       -0.7626 |
| (0.1, 0.2] | 224 | 0.1626 | 0.1384 |       -0.2049 |
| (0.2, 0.3] | 421 | 0.2555 | 0.2827 |        0.0454 |
| (0.3, 0.4] | 558 | 0.3585 | 0.3674 |       -0.0189 |
| (0.4, 0.5] | 566 | 0.453  | 0.4664 |       -0.0071 |
| (0.5, 0.6] | 547 | 0.5569 | 0.532  |       -0.0732 |
| (0.6, 0.7] | 519 | 0.6514 | 0.6397 |       -0.039  |
| (0.7, 0.8] | 401 | 0.7501 | 0.7481 |       -0.02   |
| (0.8, 0.9] | 232 | 0.8508 | 0.8664 |        0.0077 |
| (0.9, 1.0] | 129 | 0.9402 | 0.9535 |        0.0099 |

DEV = matches ≤ 2026-10-25 (1,869), HOLD = after (1,868).

## DEV: buy when Kalshi is cheaper than Pinnacle `fair_open` by ≥ thr (after fee)
| fair      |   thr |   bets |   win_pct |   avg_price |   avg_edge |     roi |   roi_ci95 |      p |
|:----------|------:|-------:|----------:|------------:|-----------:|--------:|-----------:|-------:|
| fair_open |  0    |    615 |    0.5008 |      0.5034 |     0.0404 | -0.0322 |     0.0964 | 1      |
| fair_open |  0.02 |    230 |    0.5    |      0.4548 |     0.095  |  0.0655 |     0.1747 | 0.2133 |
| fair_open |  0.04 |    113 |    0.4867 |      0.4153 |     0.1654 |  0.1334 |     0.2879 | 0.1609 |
| fair_open |  0.06 |     83 |    0.4578 |      0.3636 |     0.2077 |  0.2135 |     0.3723 | 0.1433 |
| fair_open |  0.08 |     68 |    0.4853 |      0.3406 |     0.2379 |  0.372  |     0.4352 | 0.0769 |

### HOLD (scored once) with thr 4%
|   bets |   win_pct |   avg_price |   avg_edge |    roi |   roi_ci95 |      p |
|-------:|----------:|------------:|-----------:|-------:|-----------:|-------:|
|    115 |    0.4783 |      0.4397 |     0.1307 | 0.0526 |     0.2498 | 0.4059 |

|                      |   bets |   win_pct |   avg_price |   avg_edge |     roi |   roi_ci95 |      p |
|:---------------------|-------:|----------:|------------:|-----------:|--------:|-----------:|-------:|
| KXATPCHALLENGERMATCH |     84 |    0.5119 |      0.4652 |     0.1305 |  0.0662 |     0.312  | 0.2415 |
| KXATPMATCH           |      4 |    0.5    |      0.3825 |     0.0792 |  0.2614 |     1.3002 | 0.4614 |
| KXWTACHALLENGERMATCH |     12 |    0.3333 |      0.43   |     0.1009 | -0.2507 |     0.5086 | 1      |
| KXWTAMATCH           |     15 |    0.4    |      0.3193 |     0.1694 |  0.2007 |     0.5903 | 0.3826 |

## DEV: buy when Kalshi is cheaper than Pinnacle `fair_close` by ≥ thr (after fee)
| fair       |   thr |   bets |   win_pct |   avg_price |   avg_edge |    roi |   roi_ci95 |      p |
|:-----------|------:|-------:|----------:|------------:|-----------:|-------:|-----------:|-------:|
| fair_close |  0    |    322 |    0.5342 |      0.461  |     0.0574 | 0.1273 |     0.186  | 0.0482 |
| fair_close |  0.02 |    111 |    0.5045 |      0.3767 |     0.1537 | 0.2934 |     0.3067 | 0.0624 |
| fair_close |  0.04 |     78 |    0.5128 |      0.3654 |     0.2069 | 0.3549 |     0.4046 | 0.047  |
| fair_close |  0.06 |     66 |    0.5152 |      0.3503 |     0.2356 | 0.4181 |     0.4421 | 0.0538 |
| fair_close |  0.08 |     60 |    0.5167 |      0.3413 |     0.252  | 0.4589 |     0.4781 | 0.0482 |

### HOLD (scored once) with thr 2%
|   bets |   win_pct |   avg_price |   avg_edge |    roi |   roi_ci95 |      p |
|-------:|----------:|------------:|-----------:|-------:|-----------:|-------:|
|     96 |       0.5 |       0.421 |     0.1359 | 0.1522 |     0.2819 | 0.3829 |

|                      |   bets |   win_pct |   avg_price |   avg_edge |     roi |   roi_ci95 |     p |
|:---------------------|-------:|----------:|------------:|-----------:|--------:|-----------:|------:|
| KXATPCHALLENGERMATCH |     74 |    0.5405 |      0.4542 |     0.133  |  0.1565 |     0.3392 | 0.239 |
| KXATPMATCH           |      3 |    0.6667 |      0.3333 |     0.0658 |  0.9253 |     1.6021 | 0.3   |
| KXWTACHALLENGERMATCH |      7 |    0.1429 |      0.25   |     0.1226 | -0.4498 |     0.5744 | 1     |
| KXWTAMATCH           |     12 |    0.4167 |      0.3383 |     0.1792 |  0.1862 |     0.6333 | 0.346 |
