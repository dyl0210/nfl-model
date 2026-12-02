# NHL season sim (2026-12-02): 900 remaining games, 20000 sims, team shock SD 0.15 (logit)

| team   | conf   | div          |   gp |   pts |   mean_pts |   p10 |   p90 |   playoff |   p_div |   pres |
|:-------|:-------|:-------------|-----:|------:|-----------:|------:|------:|----------:|--------:|-------:|
| CAR    | E      | Metropolitan |   27 |    45 |    117.773 |   109 |   127 |     0.998 |   0.828 |  0.567 |
| MIN    | W      | Central      |   30 |    44 |    109.468 |   100 |   119 |     0.953 |   0.42  |  0.109 |
| NJD    | E      | Metropolitan |   28 |    40 |    107.252 |    98 |   116 |     0.929 |   0.141 |  0.065 |
| COL    | W      | Central      |   27 |    37 |    106.86  |    97 |   116 |     0.909 |   0.277 |  0.067 |
| TBL    | E      | Atlantic     |   26 |    34 |    105.949 |    96 |   115 |     0.895 |   0.372 |  0.049 |
| DAL    | W      | Central      |   27 |    36 |    104.842 |    95 |   114 |     0.851 |   0.17  |  0.033 |
| OTT    | E      | Atlantic     |   29 |    39 |    104.832 |    96 |   114 |     0.875 |   0.288 |  0.031 |
| VGK    | W      | Pacific      |   29 |    38 |    103.335 |    94 |   113 |     0.905 |   0.462 |  0.021 |
| EDM    | W      | Pacific      |   30 |    42 |    102.496 |    93 |   112 |     0.882 |   0.394 |  0.015 |
| MTL    | E      | Atlantic     |   28 |    33 |    100.524 |    91 |   110 |     0.693 |   0.119 |  0.007 |
| BOS    | E      | Atlantic     |   27 |    33 |     99.673 |    90 |   109 |     0.661 |   0.105 |  0.007 |
| UTA    | W      | Central      |   29 |    33 |     99.553 |    90 |   109 |     0.635 |   0.049 |  0.005 |
| FLA    | E      | Atlantic     |   28 |    35 |     98.984 |    90 |   108 |     0.629 |   0.091 |  0.007 |
| NSH    | W      | Central      |   27 |    34 |     98.097 |    89 |   108 |     0.542 |   0.034 |  0.004 |
| STL    | W      | Central      |   27 |    31 |     97.849 |    88 |   107 |     0.542 |   0.035 |  0.004 |
| NYI    | E      | Metropolitan |   27 |    31 |     97.593 |    88 |   107 |     0.561 |   0.013 |  0.003 |
| WSH    | E      | Metropolitan |   25 |    26 |     96.36  |    87 |   106 |     0.51  |   0.01  |  0.002 |
| WPG    | W      | Central      |   29 |    32 |     94.637 |    85 |   104 |     0.353 |   0.014 |  0.001 |
| NYR    | E      | Metropolitan |   27 |    29 |     94.525 |    85 |   104 |     0.417 |   0.006 |  0.001 |
| LAK    | W      | Pacific      |   25 |    24 |     93.556 |    84 |   103 |     0.476 |   0.068 |  0.001 |
| BUF    | E      | Atlantic     |   27 |    27 |     93.287 |    84 |   103 |     0.314 |   0.018 |  0     |
| SEA    | W      | Pacific      |   25 |    26 |     90.338 |    81 |   100 |     0.305 |   0.031 |  0     |
| ANA    | W      | Pacific      |   29 |    26 |     89.512 |    80 |    99 |     0.272 |   0.025 |  0     |
| CBJ    | E      | Metropolitan |   25 |    21 |     88.808 |    79 |    98 |     0.149 |   0.001 |  0     |
| DET    | E      | Atlantic     |   27 |    23 |     88.084 |    79 |    97 |     0.119 |   0.003 |  0     |
| CGY    | W      | Pacific      |   29 |    26 |     87.475 |    78 |    97 |     0.184 |   0.012 |  0     |
| PHI    | E      | Metropolitan |   30 |    26 |     87.364 |    78 |    97 |     0.105 |   0     |  0     |
| TOR    | E      | Atlantic     |   29 |    26 |     86.898 |    78 |    96 |     0.091 |   0.002 |  0     |
| CHI    | W      | Central      |   28 |    26 |     86.22  |    77 |    95 |     0.064 |   0.001 |  0     |
| SJS    | W      | Pacific      |   30 |    26 |     86.091 |    77 |    95 |     0.126 |   0.008 |  0     |
| PIT    | E      | Metropolitan |   27 |    20 |     84.715 |    75 |    94 |     0.053 |   0     |  0     |
| VAN    | W      | Pacific      |   30 |    14 |     67.675 |    59 |    77 |     0     |   0     |  0     |

## Board vs Kalshi (taker fees)

| market            | team   |   fair |   bid |   ask |      vol | ticker                   |   edge_yes |   edge_no |   best |
|:------------------|:-------|-------:|------:|------:|---------:|:-------------------------|-----------:|----------:|-------:|
| KXNHLPLAYOFF      | FLA    |  0.629 |  0.79 |  0.8  |  4753.82 | KXNHLPLAYOFF-27-FLA      |     -0.182 |     0.149 |  0.149 |
| KXNHLPLAYOFF      | NYI    |  0.561 |  0.39 |  0.4  |  9292.81 | KXNHLPLAYOFF-27-NYI      |      0.144 |    -0.188 |  0.144 |
| KXNHLPLAYOFF      | UTA    |  0.635 |  0.77 |  0.78 |  7678.75 | KXNHLPLAYOFF-27-UTA      |     -0.157 |     0.123 |  0.123 |
| KXNHLPACIFIC      | EDM    |  0.394 |  0.53 |  0.54 | 24794.7  | KXNHLPACIFIC-27-EDM      |     -0.163 |     0.119 |  0.119 |
| KXNHLPLAYOFF      | CGY    |  0.184 |  0.08 |  0.09 |  3397.07 | KXNHLPLAYOFF-27-CGY      |      0.088 |    -0.109 |  0.088 |
| KXNHLATLANTIC     | FLA    |  0.091 |  0.19 |  0.2  |  8624.37 | KXNHLATLANTIC-27-FLA     |     -0.12  |     0.088 |  0.088 |
| KXNHLPLAYOFF      | STL    |  0.542 |  0.44 |  0.45 |  7120.03 | KXNHLPLAYOFF-27-STL      |      0.075 |    -0.119 |  0.075 |
| KXNHLATLANTIC     | BOS    |  0.105 |  0.01 |  0.03 | 35729.2  | KXNHLATLANTIC-27-BOS     |      0.073 |    -0.096 |  0.073 |
| KXNHLPLAYOFF      | WSH    |  0.51  |  0.59 |  0.6  |  4740.31 | KXNHLPLAYOFF-27-WSH      |     -0.107 |     0.063 |  0.063 |
| KXNHLPLAYOFF      | SJS    |  0.126 |  0.2  |  0.21 | 30808    | KXNHLPLAYOFF-27-SJ       |     -0.096 |     0.063 |  0.063 |
| KXNHLPLAYOFF      | TOR    |  0.091 |  0.16 |  0.17 | 18445.2  | KXNHLPLAYOFF-27-TOR      |     -0.089 |     0.06  |  0.06  |
| KXNHLPLAYOFF      | VGK    |  0.905 |  0.96 |  0.98 |   398.89 | KXNHLPLAYOFF-27-VGK      |     -0.076 |     0.052 |  0.052 |
| KXNHLPRES         | EDM    |  0.015 |  0.07 |  0.08 | 12549.3  | KXNHLPRES-27-EDM         |     -0.07  |     0.05  |  0.05  |
| KXNHLPLAYOFF      | BUF    |  0.314 |  0.38 |  0.39 |  8678.28 | KXNHLPLAYOFF-27-BUF      |     -0.093 |     0.049 |  0.049 |
| KXNHLATLANTIC     | TBL    |  0.372 |  0.3  |  0.31 | 17995.8  | KXNHLATLANTIC-27-TB      |      0.047 |    -0.087 |  0.047 |
| KXNHLPACIFIC      | LAK    |  0.068 |  0.01 |  0.02 |  2904.67 | KXNHLPACIFIC-27-LA       |      0.047 |    -0.059 |  0.047 |
| KXNHLPLAYOFF      | DET    |  0.119 |  0.06 |  0.07 |  1935.04 | KXNHLPLAYOFF-27-DET      |      0.044 |    -0.063 |  0.044 |
| KXNHLPLAYOFF      | CHI    |  0.064 |  0.11 |  0.12 | 17228.7  | KXNHLPLAYOFF-27-CHI      |     -0.063 |     0.039 |  0.039 |
| KXNHLPLAYOFF      | NYR    |  0.417 |  0.36 |  0.37 | 25781.2  | KXNHLPLAYOFF-27-NYR      |      0.031 |    -0.073 |  0.031 |
| KXNHLPRES         | CAR    |  0.567 |  0.5  |  0.52 | 24765    | KXNHLPRES-27-CAR         |      0.029 |    -0.085 |  0.029 |
| KXNHLPLAYOFF      | WPG    |  0.353 |  0.29 |  0.31 |  1749.03 | KXNHLPLAYOFF-27-WPG      |      0.028 |    -0.077 |  0.028 |
| KXNHLPRES         | TBL    |  0.049 |  0.01 |  0.02 |  2646.39 | KXNHLPRES-27-TB          |      0.028 |    -0.04  |  0.028 |
| KXNHLMETROPOLITAN | CAR    |  0.828 |  0.78 |  0.79 | 20441    | KXNHLMETROPOLITAN-27-CAR |      0.026 |    -0.06  |  0.026 |
| KXNHLPACIFIC      | VGK    |  0.462 |  0.37 |  0.42 | 10845.2  | KXNHLPACIFIC-27-VGK      |      0.025 |    -0.108 |  0.025 |
| KXNHLPLAYOFF      | MTL    |  0.693 |  0.73 |  0.74 | 12055.6  | KXNHLPLAYOFF-27-MTL      |     -0.061 |     0.023 |  0.023 |
| KXNHLPLAYOFF      | OTT    |  0.875 |  0.83 |  0.85 |  5349.87 | KXNHLPLAYOFF-27-OTT      |      0.016 |    -0.055 |  0.016 |
| KXNHLPLAYOFF      | BOS    |  0.661 |  0.62 |  0.63 | 12958.4  | KXNHLPLAYOFF-27-BOS      |      0.015 |    -0.058 |  0.015 |
| KXNHLATLANTIC     | OTT    |  0.288 |  0.22 |  0.26 | 13485.4  | KXNHLATLANTIC-27-OTT     |      0.014 |    -0.08  |  0.014 |
| KXNHLCENTRAL      | STL    |  0.035 |  0.01 |  0.02 |  1515.04 | KXNHLCENTRAL-27-STL      |      0.014 |    -0.026 |  0.014 |
| KXNHLPRES         | COL    |  0.067 |  0.02 |  0.05 |  9486.13 | KXNHLPRES-27-COL         |      0.014 |    -0.048 |  0.014 |