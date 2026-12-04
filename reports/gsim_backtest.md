# Whole-game simulator vs Kalshi NFL props (2026, leak-safe)

42,100 quoted rungs, 147 games, weeks 3-12. Log-loss / Brier: lower is better. `mid` = Kalshi pre-game mid.

| stat    |     n |   ll_kalshi |   ll_model |   ll_blend |   brier_kalshi |   brier_model |   model_mean |   mid_mean |    hit |
|:--------|------:|------------:|-----------:|-----------:|---------------:|--------------:|-------------:|-----------:|-------:|
| ALL     | 42100 |      0.4591 |     0.4768 |     0.462  |         0.1494 |        0.1556 |       0.2912 |     0.3024 | 0.3009 |
| passtd  |  1173 |      0.4337 |     0.4388 |     0.4347 |         0.1398 |        0.1412 |       0.3464 |     0.357  | 0.3529 |
| passyds |  2533 |      0.4722 |     0.5042 |     0.4826 |         0.154  |        0.166  |       0.4047 |     0.4046 | 0.4299 |
| rec     | 10570 |      0.4457 |     0.4626 |     0.4478 |         0.1444 |        0.15   |       0.303  |     0.3149 | 0.305  |
| recyds  | 14119 |      0.4964 |     0.5054 |     0.4956 |         0.1634 |        0.1668 |       0.3034 |     0.3207 | 0.3233 |
| rryds   |  1274 |      0.5307 |     0.5621 |     0.5382 |         0.177  |        0.1898 |       0.2785 |     0.2858 | 0.2936 |
| rshyds  |  7442 |      0.4865 |     0.5233 |     0.4953 |         0.1596 |        0.1728 |       0.3153 |     0.3227 | 0.3126 |
| td      |  4989 |      0.3222 |     0.3302 |     0.3236 |         0.0979 |        0.0997 |       0.1285 |     0.1338 | 0.1353 |

## Betting the model's disagreements (taker, Kalshi fees, CI clustered by game)

|   min_edge | side   |   bets |   games |   avg_pnl_c | ci95_c       |    roi |
|-----------:|:-------|-------:|--------:|------------:|:-------------|-------:|
|       0.03 | YES    |   6895 |     147 |       -2.3  | [-4.6, +0.0] | -0.079 |
|       0.03 | NO     |  10355 |     147 |       -0.78 | [-2.7, +1.0] | -0.015 |
|       0.05 | YES    |   4967 |     145 |       -2.7  | [-5.3, -0.0] | -0.09  |
|       0.05 | NO     |   7738 |     147 |       -0.15 | [-2.3, +2.0] | -0.003 |
|       0.08 | YES    |   3189 |     144 |       -3.57 | [-6.9, -0.4] | -0.117 |
|       0.08 | NO     |   4872 |     147 |        0.17 | [-2.5, +3.0] |  0.004 |
|       0.12 | YES    |   1743 |     131 |       -4.75 | [-9.1, -0.3] | -0.153 |
|       0.12 | NO     |   2555 |     146 |        0.11 | [-3.4, +3.9] |  0.003 |

## Calibration (model bins)

| bin          |     n |   model |   kalshi_mid |   actual |
|:-------------|------:|--------:|-------------:|---------:|
| (0.0, 0.05]  |  5748 |   0.028 |        0.046 |    0.04  |
| (0.05, 0.15] | 10749 |   0.095 |        0.102 |    0.108 |
| (0.15, 0.3]  |  8933 |   0.219 |        0.227 |    0.236 |
| (0.3, 0.5]   |  7481 |   0.393 |        0.415 |    0.405 |
| (0.5, 0.7]   |  5336 |   0.595 |        0.615 |    0.6   |
| (0.7, 0.85]  |  2918 |   0.77  |        0.764 |    0.761 |
| (0.85, 0.95] |   783 |   0.888 |        0.833 |    0.83  |
| (0.95, 1.0]  |    62 |   0.967 |        0.868 |    0.871 |

## Verdict (v3: snaps-based games-played fix + 2025-tuned dispersion)
Third look at the 2026 test set (v1 -> tuned v2 -> bug-fixed v3). The bias is gone (model mean 0.291 vs hit 0.301),
but Kalshi's pre-game price beats the simulator on every stat (all-props log-loss 0.459 vs 0.477) and
betting YES on model disagreements loses 2-5c/contract after fees; NO is break-even. No straight-prop edge.
Use the simulator for: correlated-bet sizing (same-game exposure), injury/role redistribution scenarios,
and combo pricing relative to Kalshi marginals -- not for standalone prop picks.
