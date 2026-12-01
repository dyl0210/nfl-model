# NHL model vs Kalshi moneylines (864 team-sides, 432 games)

log-loss: Kalshi mid 0.6587 | model 0.6684

blend weights [Kalshi, model] fit on first half: [0.661, 1.074]; second-half log-loss blend 0.6867 vs Kalshi 0.6671

Buy the side the model likes at the ask (fee incl.):
|   thr | half     |   bets |    roi |
|------:|:---------|-------:|-------:|
|  0.02 | 1st half |     96 |  0.102 |
|  0.02 | 2nd half |    111 | -0.137 |
|  0.04 | 1st half |     58 |  0.147 |
|  0.04 | 2nd half |     72 | -0.192 |
|  0.06 | 1st half |     25 |  0.171 |
|  0.06 | 2nd half |     31 | -0.184 |