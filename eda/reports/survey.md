# Whole-Kalshi survey (quote 24h before close; markets open >= 48h; spread <= 10c)

6,911 markets, 1,079 events, 87 series.

## By category
| category            |    n |   events |   calib_gap |   YES_roi | YES_ci          |   NO_roi | NO_ci           |   MAKER_NO_roi | MAKER_NO_ci     |   longshots<=15c_hit-mid |   favs>=85c_hit-mid |
|:--------------------|-----:|---------:|------------:|----------:|:----------------|---------:|:----------------|---------------:|:----------------|-------------------------:|--------------------:|
| Climate and Weather |  995 |      109 |       0.021 |    -0.007 | [-0.102,+0.100] |   -0.088 | [-0.163,-0.021] |         -0.013 | [-0.070,+0.038] |                    0.009 |               0.024 |
| Commodities         | 2725 |      198 |      -0.039 |    -0.124 | [-0.204,-0.036] |    0.037 | [-0.048,+0.125] |          0.098 | [+0.012,+0.187] |                    0.004 |              -0.074 |
| Economics           | 1255 |      267 |      -0.015 |    -0.127 | [-0.176,-0.079] |   -0.014 | [-0.051,+0.022] |          0.048 | [+0.027,+0.070] |                   -0.03  |               0.021 |
| Entertainment       |  233 |      131 |      -0.013 |    -0.219 | [-0.343,-0.111] |   -0.025 | [-0.081,+0.014] |          0.052 | [+0.025,+0.078] |                   -0.034 |               0.027 |
| Financials          |  374 |      165 |       0.061 |     0.106 | [-0.008,+0.228] |   -0.143 | [-0.199,-0.093] |         -0.056 | [-0.099,-0.008] |                    0.068 |               0     |
| Politics            | 1239 |      179 |      -0.007 |    -0.105 | [-0.169,-0.048] |   -0.019 | [-0.043,+0.006] |          0.02  | [+0.001,+0.039] |                   -0.016 |               0.006 |

## Calibration, all categories
| band        |    n |   mid |   hit |    gap |
|:------------|-----:|------:|------:|-------:|
| (0.0, 0.05] | 1762 | 0.027 | 0.014 | -0.013 |
| (0.05, 0.1] |  744 | 0.073 | 0.079 |  0.006 |
| (0.1, 0.2]  |  771 | 0.147 | 0.169 |  0.022 |
| (0.2, 0.35] |  594 | 0.269 | 0.268 | -0.001 |
| (0.35, 0.5] |  445 | 0.427 | 0.434 |  0.007 |
| (0.5, 0.65] |  419 | 0.582 | 0.547 | -0.035 |
| (0.65, 0.8] |  487 | 0.729 | 0.688 | -0.041 |
| (0.8, 0.9]  |  422 | 0.856 | 0.794 | -0.062 |
| (0.9, 0.95] |  428 | 0.931 | 0.902 | -0.03  |
| (0.95, 1.0] |  839 | 0.974 | 0.968 | -0.006 |

## Series x strategy with 95% CI above zero AND positive in both halves (candidates — many tests, expect some false positives)
| series         | title                              | category      | side     | yes_band   |   n |   events |   roi |    lo |    hi |   roi_h1 |   roi_h2 |
|:---------------|:-----------------------------------|:--------------|:---------|:-----------|----:|---------:|------:|------:|------:|---------:|---------:|
| KXSILVERD      | Silver daily                       | Commodities   | MAKER_NO | 0.8-1      |  85 |       19 | 2.77  | 0.715 | 4.982 |    2.8   |    2.743 |
| KXGOLDD        | Gold Daily                         | Commodities   | MAKER_NO | 0.8-1      | 155 |       24 | 1.735 | 0.116 | 3.57  |    1.032 |    2.42  |
| KXSILVERD      | Silver daily                       | Commodities   | NO       | 0.8-1      |  85 |       19 | 1.699 | 0.25  | 3.338 |    1.963 |    1.494 |
| KXEURUSD       | EUR/USD daily range                | Financials    | YES      | 0-0.2      |  51 |       24 | 1.064 | 0.339 | 1.899 |    1.32  |    0.931 |
| KXUSDJPY       | USD/JPY daily range                | Financials    | YES      | 0-0.2      |  75 |       21 | 0.7   | 0.142 | 1.288 |    0.305 |    1.098 |
| KXUSDJPY       | USD/JPY daily range                | Financials    | YES      | 0-1        |  82 |       21 | 0.628 | 0.162 | 1.211 |    0.045 |    1.18  |
| KXEURUSD       | EUR/USD daily range                | Financials    | YES      | 0-1        |  80 |       29 | 0.521 | 0.247 | 0.841 |    0.386 |    0.61  |
| KXYTVIEWSW     | Highest daily view count this week | Entertainment | MAKER_NO | 0-0.2      |  30 |       14 | 0.09  | 0.067 | 0.11  |    0.082 |    0.091 |
| KXYTVIEWSW     | Highest daily view count this week | Entertainment | MAKER_NO | 0-1        |  40 |       18 | 0.083 | 0.059 | 0.107 |    0.047 |    0.088 |
| KXDIESELD      | Daily Diesel Price                 | Economics     | MAKER_NO | 0-1        | 232 |       45 | 0.072 | 0.001 | 0.143 |    0.126 |    0.021 |
| KXAAAGASDSC    | South Carolina gas price           | Economics     | MAKER_NO | 0-0.2      | 128 |       35 | 0.063 | 0.052 | 0.073 |    0.046 |    0.084 |
| KXAAAGASDSC    | South Carolina gas price           | Economics     | MAKER_NO | 0-1        | 216 |       42 | 0.052 | 0.02  | 0.086 |    0.042 |    0.062 |
| KXAAAGASDFL    | Florida gas price                  | Economics     | MAKER_NO | 0-0.2      |  89 |       23 | 0.051 | 0.03  | 0.074 |    0.042 |    0.061 |
| KXAAAGASDSC    | South Carolina gas price           | Economics     | NO       | 0-0.2      |  51 |       26 | 0.051 | 0.044 | 0.06  |    0.051 |    0.051 |
| KXAAAGASDNC    | North Carolina gas price           | Economics     | MAKER_NO | 0-0.2      | 132 |       33 | 0.05  | 0.029 | 0.067 |    0.018 |    0.076 |
| KXAAAGASD      | US gas price up                    | Economics     | MAKER_NO | 0-0.2      |  89 |       52 | 0.044 | 0.002 | 0.072 |    0.075 |    0.018 |
| KXAAAGASDFL    | Florida gas price                  | Economics     | MAKER_NO | 0-1        | 144 |       28 | 0.044 | 0.005 | 0.078 |    0.025 |    0.061 |
| KXAAAGASDNC    | North Carolina gas price           | Economics     | MAKER_NO | 0-1        | 204 |       37 | 0.042 | 0.014 | 0.07  |    0.025 |    0.056 |
| KXDIESELD      | Daily Diesel Price                 | Economics     | MAKER_NO | 0-0.2      |  98 |       44 | 0.04  | 0.007 | 0.064 |    0.025 |    0.054 |
| KXVHGCB        | VoteHub GCB                        | Politics      | MAKER_NO | 0-0.2      | 192 |       30 | 0.029 | 0.003 | 0.05  |    0.049 |    0.013 |
| KXAAAGASDIN    | Indiana gas price                  | Economics     | MAKER_NO | 0-0.2      |  85 |       27 | 0.029 | 0.001 | 0.052 |    0.026 |    0.032 |
| KXTRUMPAPPROVE | Trump approval rating              | Politics      | MAKER_NO | 0-0.2      | 330 |       59 | 0.027 | 0.009 | 0.045 |    0.018 |    0.037 |
| KXTRUMPAPPROVE | Trump approval rating              | Politics      | MAKER_NO | 0-1        | 422 |       59 | 0.02  | 0.013 | 0.029 |    0.014 |    0.027 |

(tested 193 series x strategy x band combinations)
