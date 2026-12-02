# Same-game parlay (points >= a AND threes <= b): correlation model vs independence

League dependence fit on 2,825 player-games: points spread s=0.256, threes s=0.168, correlation of shooting nights rho=0.950

Validated on 28,963 Kalshi same-player same-game PTS/3PT pairs (marginals = Kalshi mids):
log-loss: correlation model 0.4706 | independence 0.4774

| bin        |     n |   model |   indep |   actual |
|:-----------|------:|--------:|--------:|---------:|
| (0.0, 0.2] | 10276 |   0.119 |   0.133 |    0.061 |
| (0.2, 0.4] |  8771 |   0.294 |   0.311 |    0.219 |
| (0.4, 0.5] |  3288 |   0.449 |   0.464 |    0.384 |
| (0.5, 0.6] |  2738 |   0.549 |   0.56  |    0.515 |
| (0.6, 0.7] |  2127 |   0.648 |   0.657 |    0.625 |
| (0.7, 0.8] |  1421 |   0.745 |   0.75  |    0.716 |
| (0.8, 1.0] |   342 |   0.826 |   0.829 |    0.836 |
