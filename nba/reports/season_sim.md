# NBA season sim (2026-12-02): HFA 1.61, game SD 13.9, team shock SD 2.0, half-life 30.0d

|      |   rating |   wins_now |   mean_wins |   p10 |   p90 |
|:-----|---------:|-----------:|------------:|------:|------:|
| SA   |      9.4 |         17 |        60.2 |    55 |    65 |
| HOU  |      6.8 |         16 |        57.5 |    52 |    63 |
| BOS  |      6.8 |         13 |        54.1 |    48 |    60 |
| LAL  |      5.1 |         16 |        54.1 |    48 |    60 |
| DET  |      4.5 |         13 |        51.6 |    45 |    58 |
| NY   |      4.8 |         12 |        51.2 |    45 |    57 |
| MIA  |      3.4 |         12 |        50.4 |    44 |    57 |
| POR  |      3.5 |         14 |        50.3 |    44 |    56 |
| DEN  |      4.6 |         11 |        50.1 |    44 |    56 |
| PHI  |      1.8 |         16 |        49.1 |    43 |    55 |
| OKC  |      4.4 |         11 |        48.8 |    43 |    55 |
| MIN  |      2.4 |         15 |        48.2 |    42 |    55 |
| ATL  |      1   |         13 |        46.3 |    40 |    53 |
| CLE  |      0.9 |          9 |        41.8 |    35 |    48 |
| GS   |     -0.9 |         11 |        40.7 |    34 |    47 |
| TOR  |      0.3 |          8 |        40.2 |    34 |    47 |
| DAL  |     -1.3 |         12 |        40.2 |    34 |    47 |
| ORL  |     -0.6 |          9 |        40   |    33 |    46 |
| MEM  |     -2.2 |         15 |        39.7 |    34 |    46 |
| PHX  |     -0.8 |          9 |        38.9 |    32 |    45 |
| LAC  |     -0   |          4 |        35.1 |    29 |    42 |
| IND  |     -3.7 |          6 |        31.1 |    25 |    37 |
| CHA  |     -3.6 |          5 |        29.7 |    23 |    36 |
| WSH  |     -5.5 |          7 |        28.7 |    23 |    35 |
| CHI  |     -6.7 |          7 |        28   |    22 |    34 |
| NO   |     -5.8 |          7 |        27.1 |    21 |    33 |
| BKN  |     -6.6 |          5 |        25.1 |    19 |    31 |
| UTAH |     -6.3 |          4 |        24.5 |    19 |    31 |
| MIL  |     -7.4 |          4 |        23.4 |    18 |    29 |
| SAC  |     -8.1 |          2 |        19.9 |    14 |    26 |
| TBD  |     -0   |          0 |         2   |     2 |     2 |

## Best edges (after taker fee; liquid only: spread <= 6c)

| market         | team   | line         |   fair |   bid |   ask |       vol | ticker                  |   edge_yes |   edge_no |   best |
|:---------------|:-------|:-------------|-------:|------:|------:|----------:|:------------------------|-----------:|----------:|-------:|
| wins           | LAC    | 30+          |  0.867 |  0.3  |  0.32 |  39562.6  | KXNBAWINS-27LAC-30      |      0.532 |    -0.582 |  0.532 |
| KXNBARECORD    | SAC    | Sacramento   |  0     |  0.48 |  0.51 |  18768.4  | KXNBARECORD-27WORST-SAC |     -0.528 |     0.462 |  0.462 |
| wins           | LAC    | 35+          |  0.55  |  0.1  |  0.13 |  29829.1  | KXNBAWINS-27LAC-35      |      0.412 |    -0.456 |  0.412 |
| wins           | IND    | 35+          |  0.244 |  0.65 |  0.66 |   5834.29 | KXNBAWINS-27IND-35      |     -0.432 |     0.39  |  0.39  |
| wins           | LAC    | 25+          |  0.982 |  0.6  |  0.63 |  14095.3  | KXNBAWINS-27LAC-25      |      0.336 |    -0.399 |  0.336 |
| wins           | IND    | 40+          |  0.043 |  0.36 |  0.37 |   8550.22 | KXNBAWINS-27IND-40      |     -0.344 |     0.301 |  0.301 |
| wins           | MIN    | 55+          |  0.102 |  0.41 |  0.43 |  52429.2  | KXNBAWINS-27MIN-55      |     -0.346 |     0.291 |  0.291 |
| wins           | PHI    | 55+          |  0.134 |  0.44 |  0.45 | 105928    | KXNBAWINS-27PHI-55      |     -0.334 |     0.289 |  0.289 |
| wins           | SAC    | 15+          |  0.889 |  0.58 |  0.62 |  10385.9  | KXNBAWINS-27SAC-15      |      0.253 |    -0.326 |  0.253 |
| wins           | MIN    | 50+          |  0.402 |  0.65 |  0.67 | 102705    | KXNBAWINS-27MIN-50      |     -0.284 |     0.232 |  0.232 |
| wins           | MEM    | 45+          |  0.163 |  0.4  |  0.41 |  10471.7  | KXNBAWINS-27MEM-45      |     -0.264 |     0.22  |  0.22  |
| KXNBAPLAYOFF   | IND    | Indiana      |  0.151 |  0.38 |  0.39 |  18484.4  | KXNBAPLAYOFF-27-IND     |     -0.255 |     0.212 |  0.212 |
| wins           | SAC    | 20+          |  0.524 |  0.27 |  0.3  |  43034.9  | KXNBAWINS-27SAC-20      |      0.21  |    -0.268 |  0.21  |
| wins           | PHI    | 50+          |  0.468 |  0.69 |  0.71 | 147068    | KXNBAWINS-27PHI-50      |     -0.256 |     0.207 |  0.207 |
| wins           | IND    | 30+          |  0.625 |  0.83 |  0.87 |   3572.23 | KXNBAWINS-27IND-30      |     -0.253 |     0.195 |  0.195 |
| wins           | MIL    | 20+          |  0.801 |  0.58 |  0.6  |  17278.3  | KXNBAWINS-27MIL-20      |      0.184 |    -0.238 |  0.184 |
| KXNBANORTHWEST | MIN    | Minnesota    |  0.18  |  0.38 |  0.4  |  57059    | KXNBANORTHWEST-26-MIN   |     -0.237 |     0.184 |  0.184 |
| KXNBAATLANTIC  | PHI    | Philadelphia |  0.152 |  0.35 |  0.36 |  39790.9  | KXNBAATLANTIC-26-PHI    |     -0.224 |     0.182 |  0.182 |
| wins           | CLE    | 45+          |  0.302 |  0.5  |  0.53 |   4770.62 | KXNBAWINS-27CLE-45      |     -0.246 |     0.18  |  0.18  |
| wins           | PHI    | 60+          |  0.015 |  0.2  |  0.22 |  44283.2  | KXNBAWINS-27PHI-60      |     -0.217 |     0.174 |  0.174 |
| KXNBAEAST1SEED | PHI    | Philadelphia |  0.084 |  0.27 |  0.28 | 131739    | KXNBAEAST1SEED-26-PHI   |     -0.211 |     0.173 |  0.173 |
| KXNBAPLAYOFF   | MEM    | Memphis      |  0.341 |  0.53 |  0.54 |  31104.4  | KXNBAPLAYOFF-27-MEM     |     -0.217 |     0.172 |  0.172 |
| wins           | TOR    | 45+          |  0.203 |  0.39 |  0.42 |  15144    | KXNBAWINS-27TOR-45      |     -0.234 |     0.171 |  0.171 |
| KXNBARECORD    | MIL    | Milwaukee    |  0     |  0.18 |  0.19 |  11613.9  | KXNBARECORD-27WORST-MIL |     -0.201 |     0.17  |  0.17  |
| KXNBANORTHWEST | DEN    | Denver       |  0.302 |  0.12 |  0.13 |  13861.1  | KXNBANORTHWEST-26-DEN   |      0.164 |    -0.19  |  0.164 |
| KXNBAATLANTIC  | BOS    | Boston       |  0.568 |  0.38 |  0.39 |  35893.5  | KXNBAATLANTIC-26-BOS    |      0.162 |    -0.205 |  0.162 |
| KXNBAEAST1SEED | BOS    | Boston       |  0.384 |  0.2  |  0.22 |  89325.5  | KXNBAEAST1SEED-26-BOS   |      0.152 |    -0.195 |  0.152 |
| KXNBACENTRAL   | DET    | Detroit      |  0.912 |  0.7  |  0.75 |  11557.8  | KXNBACENTRAL-26-DET     |      0.149 |    -0.227 |  0.149 |
| KXNBASOUTHEAST | MIA    | Miami        |  0.693 |  0.52 |  0.53 |  31007    | KXNBASOUTHEAST-26-MIA   |      0.146 |    -0.191 |  0.146 |
| KXNBARECORD    | SA     | San Antonio  |  0.491 |  0.33 |  0.34 |  25832    | KXNBARECORD-27BEST-SAS  |      0.136 |    -0.177 |  0.136 |