# Rushing-yards props: simulator vs real lines (2025 regular season)

717 player-games with a consensus line (median of US books, ~2h before kickoff).

- Over hit rate at the consensus line: 0.499 (market-implied 0.502)
- Sim median vs line: mean difference -1.9 yds
- Brier on over/under: sim 0.2681, market (no-vig) 0.2491, coin flip 0.2500
- Line MAE vs actual 23.8; sim median MAE 24.8

## Betting the simulator's edges at the best available price
|   min_edge | side   |   bets |   win_pct |     roi |   ci95 |   p_profit |
|-----------:|:-------|-------:|----------:|--------:|-------:|-----------:|
|       0.03 | over   |    196 |    0.5408 |  0.0345 | 0.1339 |     0.3069 |
|       0.03 | under  |    302 |    0.5364 |  0.0221 | 0.1074 |     0.3434 |
|       0.03 | both   |    498 |    0.5382 |  0.027  | 0.0837 |     0.2638 |
|       0.05 | over   |    167 |    0.5629 |  0.0767 | 0.1444 |     0.1496 |
|       0.05 | under  |    253 |    0.5494 |  0.0464 | 0.1171 |     0.2188 |
|       0.05 | both   |    420 |    0.5548 |  0.0585 | 0.0908 |     0.1039 |
|       0.08 | over   |    125 |    0.552  |  0.0558 | 0.1675 |     0.2575 |
|       0.08 | under  |    190 |    0.4895 | -0.0694 | 0.1355 |     1      |
|       0.08 | both   |    315 |    0.5143 | -0.0197 | 0.1054 |     1      |
|       0.12 | over   |     84 |    0.4762 | -0.0874 | 0.206  |     1      |
|       0.12 | under  |    131 |    0.4962 | -0.0553 | 0.1637 |     1      |
|       0.12 | both   |    215 |    0.4884 | -0.0678 | 0.1279 |     1      |

Edges are model probability − implied probability of the best price. 12 configs tested: multiply p-values by 12 for a Bonferroni bar.
