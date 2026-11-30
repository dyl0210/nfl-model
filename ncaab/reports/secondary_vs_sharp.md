# Kalshi secondary CBB markets vs fair value derived from Pinnacle/Circa

Tradeable strikes matched: 857 {'h1_total': 382, 'team_total': 290, 'h1_spread': 185}.

## Calibration (derived fair vs Kalshi vs outcome) by strike distance from the derived mean
|                       |   n |    won |   derived_fair |   kalshi_mid |
|:----------------------|----:|-------:|---------------:|-------------:|
| ('h1_spread', '0-2')  |  13 | 0.6154 |         0.4746 |       0.4996 |
| ('h1_spread', '2-4')  |  21 | 0.5238 |         0.3889 |       0.3902 |
| ('h1_spread', '4-7')  |  48 | 0.25   |         0.2644 |       0.2519 |
| ('h1_spread', '7+')   | 103 | 0.1262 |         0.1464 |       0.1374 |
| ('h1_total', '0-2')   | 174 | 0.6264 |         0.5012 |       0.4983 |
| ('h1_total', '2-4')   |  99 | 0.6061 |         0.5231 |       0.5178 |
| ('h1_total', '4-7')   |  84 | 0.5357 |         0.602  |       0.5947 |
| ('h1_total', '7+')    |  25 | 0.6    |         0.7669 |       0.7674 |
| ('team_total', '0-2') |  89 | 0.6067 |         0.5143 |       0.4994 |
| ('team_total', '2-4') |  77 | 0.6234 |         0.5434 |       0.5308 |
| ('team_total', '4-7') |  76 | 0.6842 |         0.644  |       0.6358 |
| ('team_total', '7+')  |  48 | 0.8542 |         0.8061 |       0.7957 |

Mean |Kalshi mid − derived fair| = 0.0169 (full-game ladders were ~0.005).

## h1_total — DEV (Nov 1-15)
|   thr |   bets |   win_pct |   avg_price |   avg_edge |      roi |   roi_ci95 |        p |
|------:|-------:|----------:|------------:|-----------:|---------:|-----------:|---------:|
|  0    |     17 |    0.4706 |      0.4212 |     0.0176 |   0.0755 |     0.6643 |   0.2983 |
|  0.02 |      6 |    0.3333 |      0.3683 |     0.0333 |  -0.1322 |     1.2872 |   1      |
|  0.04 |      1 |    0      |      0.36   |     0.0576 |  -1      |   nan      |   1      |
|  0.06 |      0 |  nan      |    nan      |   nan      | nan      |   nan      | nan      |

## h1_spread — DEV (Nov 1-15)
|   thr |   bets |   win_pct |   avg_price |   avg_edge |      roi |   roi_ci95 |   p |
|------:|-------:|----------:|------------:|-----------:|---------:|-----------:|----:|
|  0    |      6 |    0.1667 |      0.2483 |     0.0048 |  -0.3604 |     0.6566 |   1 |
|  0.02 |      0 |  nan      |    nan      |   nan      | nan      |   nan      | nan |
|  0.04 |      0 |  nan      |    nan      |   nan      | nan      |   nan      | nan |
|  0.06 |      0 |  nan      |    nan      |   nan      | nan      |   nan      | nan |

## team_total — DEV (Nov 1-15)
|   thr |   bets |   win_pct |   avg_price |   avg_edge |      roi |   roi_ci95 |   p |
|------:|-------:|----------:|------------:|-----------:|---------:|-----------:|----:|
|  0    |     11 |    0.4545 |      0.4664 |     0.0139 |  -0.0581 |     0.6061 |   1 |
|  0.02 |      3 |    0.3333 |      0.4133 |     0.0281 |  -0.2213 |     1.0942 |   1 |
|  0.04 |      1 |    1      |      0.58   |     0.0425 |   0.6748 |   nan      | nan |
|  0.06 |      0 |  nan      |    nan      |   nan      | nan      |   nan      | nan |
