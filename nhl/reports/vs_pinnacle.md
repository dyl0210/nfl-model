# NHL model vs Pinnacle closing-ish moneylines (2691 games matched)

## Log-loss (lower = better)
| season          |   games |   pinnacle |   model |
|:----------------|--------:|-----------:|--------:|
| 2024-25 (fit)   |    1264 |     0.6576 |  0.665  |
| 2025-26+ (HOLD) |    1427 |     0.6783 |  0.6827 |

Blend weights [Pinnacle, model] fit on 2024-25: [0.764, 0.581]; HOLD blend 0.6802 vs Pinnacle 0.6783

## Betting at Pinnacle's own prices when model prob - implied prob >= thr
|   thr | period          |   bets |   win |    roi | ci95             |
|------:|:----------------|-------:|------:|-------:|:-----------------|
|  0.02 | 2024-25 (fit)   |    877 | 0.405 | -0.006 | [-0.088, +0.076] |
|  0.02 | 2025-26+ (HOLD) |    796 | 0.433 | -0.008 | [-0.090, +0.073] |
|  0.04 | 2024-25 (fit)   |    646 | 0.389 | -0.014 | [-0.113, +0.084] |
|  0.04 | 2025-26+ (HOLD) |    528 | 0.407 | -0.029 | [-0.132, +0.074] |
|  0.06 | 2024-25 (fit)   |    433 | 0.374 | -0.016 | [-0.140, +0.107] |
|  0.06 | 2025-26+ (HOLD) |    288 | 0.396 | -0.025 | [-0.169, +0.119] |