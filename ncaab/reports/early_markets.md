# Early Kalshi CBB markets (18-36h before tip)

723 games with an early tradeable Kalshi quote (median 33h before the pre-tip cutoff). Sharp line already posted at the early time: 0%. Model available: 97%.

## 1. Is early Kalshi further from the final sharp line than late Kalshi?
- mean |early Kalshi − final sharp fair| = 0.0343
- mean |late Kalshi − final sharp fair|  = 0.0086
- mean |Kalshi move early→late| = 0.0343

## 2. Do early signals predict Kalshi's move (early → late)?
- model: n=698, corr(signal − early Kalshi, move) = +0.106 (p=0.00518), slope +0.026

## 3. Buy early on `model` — DEV
`avg_clv` = final sharp fair − your cost (expected value if the final sharp line is right).
|   thr |   bets |   avg_clv |   clv_pos |   p_clv |     roi |   roi_ci95 |
|------:|-------:|----------:|----------:|--------:|--------:|-----------:|
|  0    |    253 |   -0.0273 |    0.2648 |       1 | -0.0443 |     0.1551 |
|  0.02 |    226 |   -0.0283 |    0.2611 |       1 | -0.0387 |     0.1689 |
|  0.05 |    204 |   -0.0287 |    0.2647 |       1 | -0.0497 |     0.1653 |
|  0.1  |    165 |   -0.0292 |    0.2788 |       1 | -0.0843 |     0.1952 |

## 3. Buy early on `model` — HOLD
`avg_clv` = final sharp fair − your cost (expected value if the final sharp line is right).
|   thr |   bets |   avg_clv |   clv_pos |   p_clv |     roi |   roi_ci95 |
|------:|-------:|----------:|----------:|--------:|--------:|-----------:|
|  0    |    333 |   -0.0221 |    0.3093 |       1 | -0.0537 |     0.1493 |
|  0.02 |    286 |   -0.0231 |    0.2937 |       1 | -0.0265 |     0.1689 |
|  0.05 |    210 |   -0.0248 |    0.3048 |       1 | -0.0818 |     0.1616 |
|  0.1  |    128 |   -0.0267 |    0.3125 |       1 | -0.1022 |     0.2358 |

## 3. Buy early on `sharp_early` — DEV
`avg_clv` = final sharp fair − your cost (expected value if the final sharp line is right).
|   thr |   bets |
|------:|-------:|
|  0    |      0 |
|  0.02 |      0 |
|  0.05 |      0 |
|  0.1  |      0 |

## 3. Buy early on `sharp_early` — HOLD
`avg_clv` = final sharp fair − your cost (expected value if the final sharp line is right).
|   thr |   bets |   avg_clv |   clv_pos |   p_clv |   roi |   roi_ci95 |
|------:|-------:|----------:|----------:|--------:|------:|-----------:|
|  0    |      3 |   -0.0171 |    0.3333 |       1 | 0.008 |     2.3021 |
|  0.02 |      3 |   -0.0171 |    0.3333 |       1 | 0.008 |     2.3021 |
|  0.05 |      3 |   -0.0171 |    0.3333 |       1 | 0.008 |     2.3021 |
|  0.1  |      3 |   -0.0171 |    0.3333 |       1 | 0.008 |     2.3021 |
