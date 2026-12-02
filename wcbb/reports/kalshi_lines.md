# Women's CBB spreads & totals: model vs Kalshi (total SD 16.6, margin SD 11.5)

## Log-loss (lower = better)

| kind   | period   |   markets |   games |   ll_kalshi |   ll_model |
|:-------|:---------|----------:|--------:|------------:|-----------:|
| spread | DEV      |       226 |     135 |      0.5628 |     0.7909 |
| spread | HOLD     |       477 |     265 |      0.5576 |     0.6943 |
| total  | DEV      |       199 |     131 |      0.6243 |     0.6202 |
| total  | HOLD     |       686 |     300 |      0.6067 |     0.6359 |

## Taker bets at model edge >= thr (event-clustered CI)

| kind   | period   |   thr |   bets |   games |    roi |     lo |     hi |
|:-------|:---------|------:|-------:|--------:|-------:|-------:|-------:|
| spread | DEV      |  0.03 |    173 |     121 |  0.002 | -0.173 |  0.164 |
| spread | DEV      |  0.06 |    153 |     111 |  0.011 | -0.171 |  0.183 |
| spread | DEV      |  0.1  |    136 |     102 |  0.031 | -0.164 |  0.232 |
| spread | HOLD     |  0.03 |    337 |     210 | -0.092 | -0.224 |  0.037 |
| spread | HOLD     |  0.06 |    301 |     196 | -0.106 | -0.246 |  0.023 |
| spread | HOLD     |  0.1  |    249 |     168 | -0.131 | -0.28  |  0.023 |
| total  | DEV      |  0.03 |     47 |      43 | -0.042 | -0.336 |  0.215 |
| total  | DEV      |  0.06 |     22 |      22 |  0.094 | -0.283 |  0.472 |
| total  | DEV      |  0.1  |     11 |      11 | -0.145 | -0.67  |  0.399 |
| total  | HOLD     |  0.03 |    257 |     143 | -0.265 | -0.411 | -0.106 |
| total  | HOLD     |  0.06 |    135 |      86 | -0.316 | -0.504 | -0.127 |
| total  | HOLD     |  0.1  |     60 |      40 | -0.29  | -0.538 |  0.019 |