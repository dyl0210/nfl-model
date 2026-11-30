# Women's CBB: model vs Kalshi moneylines

Kalshi games with a tradeable pre-tip quote: 972; matched to model: 872 (DEV 417, HOLD 455).

## 1. Accuracy (log-loss, lower = better)
| period   |   kalshi |   model |   blend |
|:---------|---------:|--------:|--------:|
| DEV      |   0.4081 |  0.5751 |  0.3983 |
| HOLD     |   0.473  |  0.5612 |  0.4814 |

## 2. Does the model add information beyond Kalshi?  Blend weights [logit(Kalshi), logit(model)] = [1.213, 0.083] (fit on DEV). Model weight > 0 with lower HOLD log-loss for the blend = real extra information.

## 3. Betting `model` — DEV
|   thr |   bets |   win_pct |   avg_price |   avg_edge |     roi |   roi_ci95 |      p |
|------:|-------:|----------:|------------:|-----------:|--------:|-----------:|-------:|
|  0.02 |    320 |    0.55   |      0.5275 |     0.2221 |  0.0191 |     0.1419 | 0.2281 |
|  0.05 |    279 |    0.5305 |      0.503  |     0.2496 |  0.0283 |     0.1607 | 0.3579 |
|  0.08 |    237 |    0.4768 |      0.4576 |     0.2825 |  0.0123 |     0.1564 | 0.1383 |
|  0.12 |    206 |    0.4369 |      0.4244 |     0.3101 | -0.003  |     0.1775 | 1      |

### HOLD (scored once), thr 5%
|   bets |   win_pct |   avg_price |   avg_edge |     roi |   roi_ci95 |   p |
|-------:|----------:|------------:|-----------:|--------:|-----------:|----:|
|    267 |    0.3333 |      0.3754 |     0.1714 | -0.1419 |     0.2191 |   1 |

## 3. Betting `blend` — DEV
|   thr |   bets |   win_pct |   avg_price |   avg_edge |      roi |   roi_ci95 |        p |
|------:|-------:|----------:|------------:|-----------:|---------:|-----------:|---------:|
|  0.02 |    222 |    0.8604 |      0.8127 |     0.0372 |   0.046  |     0.0595 |   0.0636 |
|  0.05 |     42 |    0.8095 |      0.755  |     0.0587 |   0.0546 |     0.1611 |   0.2474 |
|  0.08 |      0 |  nan      |    nan      |   nan      | nan      |   nan      | nan      |
|  0.12 |      0 |  nan      |    nan      |   nan      | nan      |   nan      | nan      |

### HOLD (scored once), thr 2%
|   bets |   win_pct |   avg_price |   avg_edge |     roi |   roi_ci95 |   p |
|-------:|----------:|------------:|-----------:|--------:|-----------:|----:|
|    200 |     0.795 |      0.7969 |     0.0338 | -0.0153 |     0.0724 |   1 |

## 4. Buy every Kalshi price band at the ask (after fee)
| band        |   n |   avg_price |   win_rate |    roi |
|:------------|----:|------------:|-----------:|-------:|
| (0.0, 0.1]  | 220 |       0.064 |      0.045 | -0.331 |
| (0.1, 0.2]  | 180 |       0.151 |      0.072 | -0.549 |
| (0.2, 0.35] | 237 |       0.281 |      0.245 | -0.169 |
| (0.35, 0.5] | 228 |       0.431 |      0.43  | -0.04  |
| (0.5, 0.65] | 219 |       0.58  |      0.562 | -0.059 |
| (0.65, 0.8] | 239 |       0.728 |      0.732 | -0.013 |
| (0.8, 0.9]  | 183 |       0.86  |      0.913 |  0.051 |
| (0.9, 1.0]  | 238 |       0.951 |      0.958 |  0.004 |
