# Tennis model — backtest summary

Matches with opening+closing Pinnacle odds: DEV 2022-23 = 73,852, HOLD 2024-26 = 114,835.
Elo: k0=250, surface weight 0.3 (tuned on DEV log-loss). Blend coefficients [logit(open), logit(elo), logit(elo)*log(1+exp)]: [0.994, 0.1, -0.018]

## Accuracy (lower is better)
| period   | model      |   logloss |   brier |
|:---------|:-----------|----------:|--------:|
| DEV      | mkt_open   |   0.58878 | 0.20226 |
| DEV      | shin_open  |   0.58784 | 0.20204 |
| DEV      | elo        |   0.63824 | 0.22375 |
| DEV      | blend      |   0.58776 | 0.20203 |
| DEV      | mkt_close  |   0.58436 | 0.20048 |
| DEV      | shin_close |   0.58344 | 0.20027 |
| HOLD     | mkt_open   |   0.58425 | 0.20049 |
| HOLD     | shin_open  |   0.58365 | 0.20034 |
| HOLD     | elo        |   0.60969 | 0.21143 |
| HOLD     | blend      |   0.58363 | 0.20034 |
| HOLD     | mkt_close  |   0.58148 | 0.19935 |
| HOLD     | shin_close |   0.58085 | 0.19918 |

- DEV: corr(blend − open, close − open) = +0.108 (p=7.1e-189); slope +0.922
- HOLD: corr(blend − open, close − open) = +nan (p=nan); slope +nan

## DEV betting grid (bets at opening price)
| model   |   thr |   bets |   win_pct |   avg_odds |     roi |   roi_ci95 |   p_roi |   avg_clv |   clv_pos |    p_clv |
|:--------|------:|-------:|----------:|-----------:|--------:|-----------:|--------:|----------:|----------:|---------:|
| blend   |  0.02 |     23 |    0.4783 |     1.7378 | -0.2345 |     0.3444 |       1 |    0.0057 |    0.5217 |   0.4157 |
| elo     |  0.02 |  56343 |    0.374  |     3.2699 | -0.0999 |     0.0115 |       1 |   -0.0855 |    0.2302 |   1      |
| blend   |  0.04 |      4 |    0.5    |     2.2058 | -0.1293 |     1.0433 |       1 |    0.0066 |    0.5    |   0.4818 |
| elo     |  0.04 |  52799 |    0.3631 |     3.3488 | -0.1034 |     0.0121 |       1 |   -0.087  |    0.2304 |   1      |
| blend   |  0.06 |      1 |    0      |     2.46   | -1      |   nan      |       1 |    0.3728 |    1      | nan      |
| elo     |  0.06 |  49415 |    0.3521 |     3.4263 | -0.1081 |     0.0127 |       1 |   -0.0886 |    0.23   |   1      |
| blend   |  0.08 |      1 |    0      |     2.46   | -1      |   nan      |       1 |    0.3728 |    1      | nan      |
| elo     |  0.08 |  46359 |    0.3432 |     3.5052 | -0.1111 |     0.0132 |       1 |   -0.09   |    0.2303 |   1      |
| blend   |  0.12 |      1 |    0      |     2.46   | -1      |   nan      |       1 |    0.3728 |    1      | nan      |
| elo     |  0.12 |  40749 |    0.3252 |     3.6641 | -0.1165 |     0.0145 |       1 |   -0.093  |    0.229  |   1      |

**No blend threshold produced ≥1000 DEV bets: the blend barely departs from the opening line, so there is nothing to bet. See elo_gap.md for the raw-Elo disagreement test.**