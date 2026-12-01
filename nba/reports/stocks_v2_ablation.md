# Steals/blocks v2 — ablation (player-game log-loss, sum over k=1..4; lower = better)

## stl
| step                                                               |   K |   R |   span |   w_ewm |   pace |   opp |   opp_k |   blow |   prior |   home |     dev |    hold | kept   |
|:-------------------------------------------------------------------|----:|----:|-------:|--------:|-------:|------:|--------:|-------:|--------:|-------:|--------:|--------:|:-------|
| base (rate/min, shrink, EWM5 minutes)                              | 400 |   8 |      5 |     0.6 |      0 |     0 |      10 |   0    |     0   |      0 | 1.39048 | 1.40569 | True   |
| minutes projection                                                 | 400 |   8 |     10 |     1   |      0 |     0 |      10 |   0    |     0   |      0 | 1.39023 | 1.40626 | True   |
| pace (per-possession rate x expected possessions)                  | 400 |   8 |     10 |     1   |      1 |     0 |      10 |   0    |     0   |      0 | 1.38969 | 1.4061  | True   |
| opponent per-possession factor                                     | 400 |   8 |     10 |     1   |      1 |     1 |      20 |   0    |     0   |      0 | 1.38883 | 1.40515 | True   |
| role-based prior (assist rate for steals, rebound rate for blocks) | 400 |   8 |     10 |     1   |      1 |     1 |      20 |   0    |     0.5 |      0 | 1.38963 | 1.40687 | False  |
| blowout minutes cut (|spread| > 6)                                 | 400 |   8 |     10 |     1   |      1 |     1 |      20 |   0.01 |     0   |      0 | 1.38839 | 1.40475 | True   |
| re-tune K, R                                                       | 400 |   8 |     10 |     1   |      1 |     1 |      20 |   0.01 |     0   |      0 | 1.38839 | 1.40475 | False  |

## blk
| step                                                               |   K |   R |   span |   w_ewm |   pace |   opp |   opp_k |   blow |   prior |   home |     dev |    hold | kept   |
|:-------------------------------------------------------------------|----:|----:|-------:|--------:|-------:|------:|--------:|-------:|--------:|-------:|--------:|--------:|:-------|
| base (rate/min, shrink, EWM5 minutes)                              | 100 |   2 |      5 |     0.6 |      0 |   0   |      10 |   0    |       0 |      0 | 1.04097 | 0.92065 | True   |
| minutes projection                                                 | 100 |   2 |     10 |     0.4 |      0 |   0   |      10 |   0    |       0 |      0 | 1.04042 | 0.92081 | True   |
| pace (per-possession rate x expected possessions)                  | 100 |   2 |     10 |     0.4 |      1 |   0   |      10 |   0    |       0 |      0 | 1.04028 | 0.92053 | True   |
| opponent per-possession factor                                     | 100 |   2 |     10 |     0.4 |      1 |   0.5 |      20 |   0    |       0 |      0 | 1.03985 | 0.91978 | True   |
| role-based prior (assist rate for steals, rebound rate for blocks) | 100 |   2 |     10 |     0.4 |      1 |   0.5 |      20 |   0    |       1 |      0 | 1.03415 | 0.91484 | True   |
| blowout minutes cut (|spread| > 6)                                 | 100 |   2 |     10 |     0.4 |      1 |   0.5 |      20 |   0.02 |       1 |      0 | 1.03337 | 0.91449 | True   |
| re-tune K, R                                                       | 100 |   4 |     10 |     0.4 |      1 |   0.5 |      20 |   0.02 |       1 |      0 | 1.03324 | 0.91082 | True   |
