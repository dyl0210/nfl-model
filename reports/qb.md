# Starting QB research

`qb_delta` = starter's pre-game rating − EW rating of the team's recent QB play (EPA/dropback). Negative = downgrade (backup in). `miss` = result − closing spread.

- **all games** (n=5598): margin per +0.1 EPA/db QB edge = -2.66 pts; closing-line miss per +0.1 = -0.17 pts (r=-0.014, p=0.308)
- **QB-change games** (n=1161): margin per +0.1 EPA/db QB edge = -0.97 pts; closing-line miss per +0.1 = +0.55 pts (r=+0.052, p=0.074)

## QB-change games: does the close get it right?
| bucket           |   games |   mean_miss |   home_cover |     p |
|:-----------------|--------:|------------:|-------------:|------:|
| home much worse  |     120 |      -0.825 |        0.415 | 0.496 |
| home worse       |     286 |      -0.682 |        0.473 | 0.382 |
| similar          |     367 |      -0.952 |        0.474 | 0.181 |
| home better      |     268 |       0.549 |        0.511 | 0.487 |
| home much better |     120 |       1.096 |        0.504 | 0.369 |

## Stability by era (QB-change games)
| era     |   games |   slope_per_0.1 |     p |
|:--------|--------:|----------------:|------:|
| 2006-16 |     568 |           0.381 | 0.372 |
| 2017-26 |     593 |           0.735 | 0.098 |

## Tuesday line on QB-change games (2020-26)
n=401. Line move Tuesday→close per +0.1 QB edge: +0.24 pts (r=+0.158, p=0.0015). Tuesday-line miss per +0.1: +1.19 (r=+0.112, p=0.0251).

## Clean measure: new starter vs previous starter (rating difference, EPA/db)

- all swaps (n=1142): closing-line miss per +0.1 swap = +0.74 pts (r=+0.048, p=0.103)
- 2006-16 (n=549): closing-line miss per +0.1 swap = +0.54 pts (r=+0.034, p=0.422)
- 2017-26 (n=593): closing-line miss per +0.1 swap = +0.90 pts (r=+0.061, p=0.140)

| bucket             |   games |   mean_miss |   home_cover |
|:-------------------|--------:|------------:|-------------:|
| home big downgrade |      49 |      -4.929 |        0.312 |
| home downgrade     |     271 |      -1.162 |        0.464 |
| small              |     489 |       0.215 |        0.504 |
| home upgrade       |     290 |       0.384 |        0.496 |
| home big upgrade   |      43 |      -0.244 |        0.419 |

Tuesday→close move per +0.1 swap: +0.68 pts (r=+0.314, p=0.0000, n=401)

## Rule: back the side whose starting QB is the bigger upgrade (|swap| ≥ 0.10), −110
| line             | period             |   bets |   win_pct |     roi |      p |
|:-----------------|:-------------------|-------:|----------:|--------:|-------:|
| closing          | 2006-26            |    286 |    0.521  | -0.0054 | 0.5618 |
| closing          | 2017-26            |    171 |    0.5088 | -0.0287 | 0.6811 |
| Tuesday (median) | 2020-26            |    106 |    0.566  |  0.0806 | 0.2199 |
| closing          | 2020-26 same games |    106 |    0.5    | -0.0455 | 0.7219 |
