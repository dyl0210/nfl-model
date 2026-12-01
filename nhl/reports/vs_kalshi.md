# NHL model vs Kalshi moneylines (864 team-sides, 432 games)

log-loss: Kalshi mid 0.6587 | model 0.6675

blend weights [Kalshi, model] fit on first half: [0.692, 1.119]; second-half log-loss blend 0.6813 vs Kalshi 0.6671

Buy the side the model likes at the ask (fee incl.):
|   thr | half     |   bets |    roi |
|------:|:---------|-------:|-------:|
|  0.02 | 1st half |    110 | -0.02  |
|  0.02 | 2nd half |    110 | -0.164 |
|  0.04 | 1st half |     56 |  0.088 |
|  0.04 | 2nd half |     62 | -0.263 |
|  0.06 | 1st half |     27 |  0.35  |
|  0.06 | 2nd half |     29 | -0.162 |