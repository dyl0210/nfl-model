# Rushing-yards simulator calibration (RB games 2023-2025, sample)

n=3163 player-games. A calibrated simulator puts the actual result in each decile of its distribution 10% of the time.

| decile | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| share | 0.122 | 0.109 | 0.093 | 0.087 | 0.087 | 0.092 | 0.095 | 0.101 | 0.099 | 0.116 |

- actual over sim median: 0.503 (target 0.5)
- inside 25-75%: 0.457 (target 0.5)
- inside 10-90%: 0.763 (target 0.8)
- carries: predicted mean 11.80, actual mean 11.73, MAE 4.27
- yards MAE (median) 24.8
