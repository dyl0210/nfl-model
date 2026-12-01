# NHL model vs Pinnacle closing-ish moneylines (2691 games matched)

## Log-loss (lower = better)
| season          |   games |   pinnacle |   model |
|:----------------|--------:|-----------:|--------:|
| 2024-25 (fit)   |    1264 |     0.6576 |  0.6653 |
| 2025-26+ (HOLD) |    1427 |     0.6783 |  0.6831 |

Blend weights [Pinnacle, model] fit on 2024-25: [0.78, 0.547]; HOLD blend 0.6807 vs Pinnacle 0.6783

## Betting at Pinnacle's own prices when model prob - implied prob >= thr
|   thr | period          |   bets |   win |    roi | ci95             |
|------:|:----------------|-------:|------:|-------:|:-----------------|
|  0.02 | 2024-25 (fit)   |    856 | 0.397 | -0.019 | [-0.103, +0.064] |
|  0.02 | 2025-26+ (HOLD) |    777 | 0.423 | -0.038 | [-0.120, +0.043] |
|  0.04 | 2024-25 (fit)   |    619 | 0.384 | -0.011 | [-0.113, +0.090] |
|  0.04 | 2025-26+ (HOLD) |    482 | 0.396 | -0.067 | [-0.173, +0.040] |
|  0.06 | 2024-25 (fit)   |    439 | 0.378 | -0.002 | [-0.126, +0.121] |
|  0.06 | 2025-26+ (HOLD) |    260 | 0.388 | -0.04  | [-0.191, +0.112] |