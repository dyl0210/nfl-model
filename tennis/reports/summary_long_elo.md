# Long-history Elo vs Pinnacle

Matches (both players ≥20 career matches in Sackmann 2000-): DEV 57,152, HOLD 91,428.
Blend coefficients [logit(open), logit(long Elo), logit(2021+ Elo)]: [0.993, 0.006, 0.008]

## Accuracy (log-loss; last row per period = correlation)
| period   | model                             |   logloss |
|:---------|:----------------------------------|----------:|
| DEV      | shin_open                         |   0.60138 |
| DEV      | lelo                              |   0.61932 |
| DEV      | elo                               |   0.64008 |
| DEV      | blend2                            |   0.60137 |
| DEV      | shin_close                        |   0.59758 |
| DEV      | corr(edge vs open, move to close) |   0.13291 |
| HOLD     | shin_open                         |   0.59673 |
| HOLD     | lelo                              |   0.61988 |
| HOLD     | elo                               |   0.61929 |
| HOLD     | blend2                            |   0.59673 |
| HOLD     | shin_close                        |   0.59391 |
| HOLD     | corr(edge vs open, move to close) |   0.07968 |

## DEV betting grid (blend at opening price)
|   thr |   bets |
|------:|-------:|
|  0.01 |      0 |
|  0.02 |      0 |
|  0.03 |      0 |
|  0.05 |      0 |
|  0.08 |      0 |

No DEV threshold produced ≥300 bets — the blend barely departs from the opening line.

## HOLD log-loss by tier
| gender   | level      |     n |   ll_open |   ll_blend |   ll_close |
|:---------|:-----------|------:|----------:|-----------:|-----------:|
| atp      | Challenger | 23384 |   0.6097  |    0.60973 |    0.60709 |
| atp      | Grand Slam |  2444 |   0.56529 |    0.56515 |    0.5636  |
| atp      | ITF        | 19788 |   0.5892  |    0.58919 |    0.58662 |
| atp      | Main tour  |  4626 |   0.60755 |    0.60748 |    0.60456 |
| atp      | Masters    |  2646 |   0.62353 |    0.62369 |    0.61856 |
| wta      | Challenger | 22424 |   0.59819 |    0.59818 |    0.59571 |
| wta      | Grand Slam |  2281 |   0.57196 |    0.57189 |    0.56782 |
| wta      | ITF        |  6929 |   0.57254 |    0.57247 |    0.57107 |
| wta      | Main tour  |  4087 |   0.59039 |    0.59047 |    0.58459 |
| wta      | Masters    |  2634 |   0.60818 |    0.60815 |    0.60309 |
