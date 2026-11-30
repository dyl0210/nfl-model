# Kalshi men's CBB moneylines vs Pinnacle/Circa — backtest

Kalshi games with a pre-game price: 1,344; matched to a sharp snapshot taken before the Kalshi price: 763 ({'circasports+pinnacle': 380, 'pinnacle': 328, 'circasports': 55}).

Tradeable quotes (spread <= 5c): 762 of 763. Mean |Kalshi mid − sharp fair| = 0.009; mean minutes between sharp snapshot and Kalshi price = 123.

## Accuracy before tip
| source              |   logloss |
|:--------------------|----------:|
| Kalshi mid          |    0.555  |
| Pinnacle/Circa fair |    0.5537 |

## DEV (Nov 1-15, 299 games): buy when Kalshi is ≥ thr cheaper than sharp fair, after fee
|   thr |   bets |   win_pct |   avg_price |   avg_edge |      roi |   roi_ci95 |        p |
|------:|-------:|----------:|------------:|-----------:|---------:|-----------:|---------:|
|  0    |     32 |    0.625  |      0.5838 |     0.0094 |   0.049  |     0.3638 |   0.4022 |
|  0.01 |      9 |    0.8889 |      0.5567 |     0.0247 |   0.5557 |     0.7765 |   0.0283 |
|  0.02 |      4 |    0.75   |      0.5225 |     0.0376 |   0.3945 |     1.6697 |   0.1933 |
|  0.03 |      3 |    1      |      0.47   |     0.0417 |   1.0604 |     1.6186 |   0.1074 |
|  0.05 |      0 |  nan      |    nan      |   nan      | nan      |   nan      | nan      |

## All +EV Kalshi prices (thr 0) by price band, whole period
| band       |   bets |   win_pct |   avg_price |   avg_edge |     roi |   roi_ci95 |      p |
|:-----------|-------:|----------:|------------:|-----------:|--------:|-----------:|-------:|
| (0.0, 0.2] |     25 |    0.04   |      0.0708 |     0.003  | -0.4688 |     0.4118 | 1      |
| (0.2, 0.4] |     11 |    0.4545 |      0.3045 |     0.0154 |  0.4241 |     1.1158 | 0.164  |
| (0.4, 0.6] |     23 |    0.4348 |      0.5048 |     0.0118 | -0.1673 |     0.4082 | 1      |
| (0.6, 0.8] |     15 |    0.8    |      0.7007 |     0.0133 |  0.1186 |     0.3015 | 0.1988 |
| (0.8, 1.0] |     16 |    1      |      0.8894 |     0.0031 |  0.1158 |     0.0216 | 0      |
