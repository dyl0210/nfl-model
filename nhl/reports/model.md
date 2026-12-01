# NHL bottom-up model (no market data) — walk-forward

extras kept by ablation: []; chosen ratings: {'hl': 20, 'k': 15, 'gk': 600}; fitted [scale, home ice, b2b, goalie weight, PP weight, tie inflation, OT home win] = [1.372, 1.05, 0.923, 0.804, 0.101, 1.322, 0.52] (fit on 2024-25 only)

## Win probability (incl. OT/SO)
|   season |   games | role   |   logloss_model |   logloss_home_rate |   brier |   pred_ties |   actual_ties |   pred_goals |   actual_reg_goals |
|---------:|--------:|:-------|----------------:|--------------------:|--------:|------------:|--------------:|-------------:|-------------------:|
| 20242025 |    1312 | fit    |          0.665  |              0.6853 |  0.2363 |      0.2083 |        0.2066 |       5.8104 |             5.8742 |
| 20252026 |    1312 | HOLD   |          0.683  |              0.6955 |  0.2451 |      0.2036 |        0.2485 |       6.0995 |             6.0053 |
| 20262027 |     435 | HOLD   |          0.6678 |              0.6961 |  0.2376 |      0.201  |        0.2115 |       6.1926 |             6.1195 |

## Calibration on HOLD
| band         |   n |   pred |   actual |
|:-------------|----:|-------:|---------:|
| (0.0, 0.35]  |   3 |  0.328 |    0     |
| (0.35, 0.45] | 100 |  0.423 |    0.34  |
| (0.45, 0.55] | 741 |  0.509 |    0.48  |
| (0.55, 0.65] | 788 |  0.591 |    0.555 |
| (0.65, 1.0]  | 115 |  0.677 |    0.73  |
