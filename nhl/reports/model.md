# NHL bottom-up model (no market data) — walk-forward

extras kept by ablation: ['tz', 'density', 'gk_load']; chosen ratings: {'hl': 20, 'k': 15, 'gk': 600}; fitted [scale, home ice, b2b, goalie weight, PP weight, tie inflation, OT home win] = [1.369, 1.009, 0.935, 0.818, 0.104, 1.382, 0.52, -0.013, 0.019, 0.036] (fit on 2024-25 only)

## Win probability (incl. OT/SO)
|   season |   games | role   |   logloss_model |   logloss_home_rate |   brier |   pred_ties |   actual_ties |   pred_goals |   actual_reg_goals |
|---------:|--------:|:-------|----------------:|--------------------:|--------:|------------:|--------------:|-------------:|-------------------:|
| 20242025 |    1312 | fit    |          0.6644 |              0.6853 |  0.236  |      0.2084 |        0.2066 |       5.8104 |             5.8742 |
| 20252026 |    1312 | HOLD   |          0.683  |              0.6955 |  0.245  |      0.2355 |        0.2485 |       6.0892 |             6.0053 |
| 20262027 |     435 | HOLD   |          0.667  |              0.6961 |  0.2372 |      0.2266 |        0.2115 |       6.1842 |             6.1195 |

## Calibration on HOLD
| band         |   n |   pred |   actual |
|:-------------|----:|-------:|---------:|
| (0.0, 0.35]  |   4 |  0.334 |    0     |
| (0.35, 0.45] | 113 |  0.423 |    0.363 |
| (0.45, 0.55] | 763 |  0.507 |    0.469 |
| (0.55, 0.65] | 781 |  0.59  |    0.574 |
| (0.65, 1.0]  |  86 |  0.676 |    0.744 |
