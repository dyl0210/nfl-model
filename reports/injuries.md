# Injury features experiment

Games 2013+; DEV 2016-2021, HOLD 2022-2026. Negative dm_t = first model more accurate.

## DEV — sides accuracy (1622 games)
| model              |   rmse |    mae |
|:-------------------|-------:|-------:|
| spread_line        | 12.886 |  9.946 |
| pred_base_raw      | 13.251 | 10.326 |
| pred_base_resid    | 12.922 |  9.993 |
| pred_inj_raw       | 13.227 | 10.276 |
| pred_inj_resid     | 12.955 | 10.006 |
| pred_elo_raw       | 13.312 | 10.364 |
| pred_elo_resid     | 12.904 |  9.986 |
| pred_elo_inj_raw   | 13.27  | 10.31  |
| pred_elo_inj_resid | 12.937 | 10     |

## DEV — sides significance
| compare                              |    dm_t |      p |
|:-------------------------------------|--------:|-------:|
| pred_inj_raw vs pred_base_raw        | -0.7591 | 0.4479 |
| pred_elo_inj_raw vs pred_elo_raw     | -1.2446 | 0.2134 |
| pred_inj_resid vs pred_base_resid    |  2.4858 | 0.013  |
| pred_elo_inj_resid vs pred_elo_resid |  2.4564 | 0.0141 |
| pred_elo_inj_resid vs spread_line    |  1.9864 | 0.0472 |
| pred_inj_resid vs spread_line        |  2.4479 | 0.0145 |

## DEV — totals accuracy
| model            |   rmse |    mae |
|:-----------------|-------:|-------:|
| total_line       | 13.36  | 10.613 |
| pred_tbase_raw   | 13.813 | 10.928 |
| pred_tbase_resid | 13.392 | 10.647 |
| pred_tinj_raw    | 13.799 | 10.92  |
| pred_tinj_resid  | 13.401 | 10.65  |

## DEV — totals significance
| compare                             |   dm_t |      p |
|:------------------------------------|-------:|-------:|
| pred_tinj_resid vs pred_tbase_resid | 0.8564 | 0.3919 |
| pred_tinj_resid vs total_line       | 1.4593 | 0.1447 |

## DEV — betting (closing line)
| model              |   thr |   bets |   win_pct |     roi |   roi_lo |   roi_hi |   p_vs_breakeven |
|:-------------------|------:|-------:|----------:|--------:|---------:|---------:|-----------------:|
| pred_base_resid    |     1 |    593 |    0.524  |  0.0281 |  -0.0526 |   0.106  |           0.5135 |
| pred_base_resid    |     2 |    131 |    0.5156 |  0.0132 |  -0.1365 |   0.1808 |           0.6083 |
| pred_inj_resid     |     1 |    654 |    0.5078 | -0.0027 |  -0.0787 |   0.0696 |           0.8029 |
| pred_inj_resid     |     2 |    173 |    0.4702 | -0.0736 |  -0.2295 |   0.0891 |           0.9288 |
| pred_elo_resid     |     1 |    480 |    0.5011 | -0.0146 |  -0.0919 |   0.0645 |           0.8495 |
| pred_elo_resid     |     2 |     62 |    0.4355 | -0.1344 |  -0.3808 |   0.1149 |           0.9357 |
| pred_elo_inj_resid |     1 |    567 |    0.5027 | -0.0125 |  -0.0915 |   0.0651 |           0.8503 |
| pred_elo_inj_resid |     2 |    100 |    0.4747 | -0.0594 |  -0.2361 |   0.1239 |           0.8594 |
| pred_tbase_resid   |     1 |    641 |    0.489  | -0.0468 |  -0.121  |   0.0257 |           0.9638 |
| pred_tbase_resid   |     2 |     60 |    0.4833 | -0.0575 |  -0.3272 |   0.2309 |           0.7756 |
| pred_tinj_resid    |     1 |    697 |    0.5    | -0.0274 |  -0.0941 |   0.0399 |           0.9014 |
| pred_tinj_resid    |     2 |    121 |    0.4876 | -0.0492 |  -0.2123 |   0.1101 |           0.8128 |

## Points per 1.0 'full-time starter missing' (2013-2021)
|             |   margin_coef |   beyond_line_coef |
|:------------|--------------:|-------------------:|
| d_inj_qb    |         0.613 |              0.699 |
| d_inj_ol    |        -0.185 |             -0.181 |
| d_inj_skill |         0.587 |              0.605 |
| d_inj_front |        -0.206 |             -0.202 |
| d_inj_db    |         0.133 |              0.141 |

## HOLD — sides accuracy (1306 games)
| model              |   rmse |   mae |
|:-------------------|-------:|------:|
| spread_line        | 12.348 | 9.51  |
| pred_base_raw      | 12.74  | 9.864 |
| pred_base_resid    | 12.385 | 9.561 |
| pred_inj_raw       | 12.648 | 9.82  |
| pred_inj_resid     | 12.384 | 9.57  |
| pred_elo_raw       | 12.844 | 9.937 |
| pred_elo_resid     | 12.375 | 9.537 |
| pred_elo_inj_raw   | 12.735 | 9.882 |
| pred_elo_inj_resid | 12.374 | 9.548 |

## HOLD — sides significance
| compare                              |    dm_t |      p |
|:-------------------------------------|--------:|-------:|
| pred_inj_raw vs pred_base_raw        | -2.0185 | 0.0437 |
| pred_elo_inj_raw vs pred_elo_raw     | -2.1898 | 0.0287 |
| pred_inj_resid vs pred_base_resid    | -0.0823 | 0.9344 |
| pred_elo_inj_resid vs pred_elo_resid | -0.095  | 0.9243 |
| pred_elo_inj_resid vs spread_line    |  1.2257 | 0.2205 |
| pred_inj_resid vs spread_line        |  1.615  | 0.1065 |

## HOLD — totals accuracy
| model            |   rmse |    mae |
|:-----------------|-------:|-------:|
| total_line       | 13.066 | 10.243 |
| pred_tbase_raw   | 13.458 | 10.673 |
| pred_tbase_resid | 13.044 | 10.281 |
| pred_tinj_raw    | 13.422 | 10.626 |
| pred_tinj_resid  | 13.028 | 10.266 |

## HOLD — totals significance
| compare                             |    dm_t |      p |
|:------------------------------------|--------:|-------:|
| pred_tinj_resid vs pred_tbase_resid | -1.6805 | 0.0931 |
| pred_tinj_resid vs total_line       | -1.2399 | 0.2152 |

## HOLD — betting (closing line)
| model              |   thr |   bets |   win_pct |     roi |   roi_lo |   roi_hi |   p_vs_breakeven |
|:-------------------|------:|-------:|----------:|--------:|---------:|---------:|-----------------:|
| pred_base_resid    |     1 |    137 |    0.4074 | -0.2109 |  -0.3813 |  -0.0287 |           0.9974 |
| pred_base_resid    |     2 |      5 |    0.4    | -0.2259 |  -1      |   0.9353 |           0.8408 |
| pred_inj_resid     |     1 |    276 |    0.4778 | -0.0814 |  -0.2166 |   0.0466 |           0.9423 |
| pred_inj_resid     |     2 |     27 |    0.5185 |  0.0037 |  -0.3772 |   0.392  |           0.5986 |
| pred_elo_resid     |     1 |     96 |    0.4362 | -0.1525 |  -0.3495 |   0.0458 |           0.9644 |
| pred_elo_resid     |     2 |      1 |    1      |  0.9091 |   0.9091 |   0.9091 |           0.5238 |
| pred_elo_inj_resid |     1 |    231 |    0.5022 | -0.035  |  -0.1878 |   0.1114 |           0.7637 |
| pred_elo_inj_resid |     2 |     17 |    0.6471 |  0.2381 |  -0.2923 |   0.7894 |           0.2203 |
| pred_tbase_resid   |     1 |    424 |    0.4905 | -0.0591 |  -0.148  |   0.0306 |           0.9218 |
| pred_tbase_resid   |     2 |     78 |    0.5256 |  0.0074 |  -0.1682 |   0.1897 |           0.5329 |
| pred_tinj_resid    |     1 |    496 |    0.4767 | -0.0849 |  -0.1686 |  -0.0054 |           0.9838 |
| pred_tinj_resid    |     2 |    105 |    0.5524 |  0.0578 |  -0.0916 |   0.2061 |           0.3131 |
