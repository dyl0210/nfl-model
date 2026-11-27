# Early-week (Tuesday) lines, 2020-2026

1746 completed regular-season games with a Tuesday snapshot (median of US books). Bets are taken at the **best** Tuesday number across books, graded at −110. CLV = points better than the closing consensus line (nflverse). Walk-forward: each season's model trained only on earlier seasons.

## How much do lines move Tuesday → close?
| market   |   mean_abs_move |   share_moved |   share_moved_1+ |   close_more_accurate |   rmse_tuesday |   rmse_close |
|:---------|----------------:|--------------:|-----------------:|----------------------:|---------------:|-------------:|
| spread   |           0.908 |         0.748 |            0.406 |                 0.388 |         12.669 |       12.587 |
| total    |           0.987 |         0.816 |            0.513 |                 0.428 |         13.215 |       13.093 |

`close_more_accurate` counts games where the close was strictly closer to the result (ties excluded from neither side).

## Q1. Does model edge vs Tuesday line predict where the line moves?
slope = points of closing-line movement per point of model edge (0 = no information; 1 = the market moves fully to the model).
| market   | model              |   r_edge_vs_move |   slope |      p |   model_rmse |   p_holm |
|:---------|:-------------------|-----------------:|--------:|-------:|-------------:|---------:|
| side     | pred_elo_raw       |           0.0534 |  0.0239 | 0.0255 |      13.0597 |   0.0255 |
| side     | pred_elo_resid     |           0.0636 |  0.1402 | 0.0078 |      12.676  |   0.0156 |
| side     | pred_epa_elo_raw   |           0.1092 |  0.0517 | 0      |      12.979  |   0      |
| side     | pred_epa_elo_resid |           0.0773 |  0.137  | 0.0012 |      12.6702 |   0.0049 |
| total    | pred_tot_raw       |           0.2171 |  0.0917 | 0      |      13.4689 |   0      |
| total    | pred_tot_resid     |           0.077  |  0.1206 | 0.0013 |      13.196  |   0.0049 |

## Q2. Betting the best Tuesday number
| market   | model              |   thr |   bets |   win_pct |      roi |    p_roi |   mean_clv |   clv_pos_rate |   p_clv |   p_roi_holm |   p_clv_holm |
|:---------|:-------------------|------:|-------:|----------:|---------:|---------:|-----------:|---------------:|--------:|-------------:|-------------:|
| side     | pred_elo_raw       |     1 |   1268 |    0.5097 |  -0.0262 |   0.8458 |     0.5524 |         0.5197 |  0      |            1 |       0      |
| side     | pred_elo_raw       |     2 |    873 |    0.5047 |  -0.0355 |   0.8747 |     0.5349 |         0.5189 |  0      |            1 |       0      |
| side     | pred_elo_raw       |     3 |    561 |    0.5191 |  -0.0088 |   0.6036 |     0.4813 |         0.5223 |  0      |            1 |       0      |
| side     | pred_elo_resid     |     1 |    210 |    0.5024 |  -0.0403 |   0.7537 |     0.5833 |         0.4857 |  0      |            1 |       0      |
| side     | pred_elo_resid     |     2 |      6 |    0.1667 |  -0.6818 |   0.9883 |     0      |         0.5    |  1      |            1 |       1      |
| side     | pred_elo_resid     |     3 |      0 |  nan      | nan      | nan      |   nan      |       nan      |  1      |            1 |       1      |
| side     | pred_epa_elo_raw   |     1 |   1274 |    0.521  |  -0.0052 |   0.5894 |     0.624  |         0.5557 |  0      |            1 |       0      |
| side     | pred_epa_elo_raw   |     2 |    831 |    0.521  |  -0.0051 |   0.5765 |     0.6793 |         0.5572 |  0      |            1 |       0      |
| side     | pred_epa_elo_raw   |     3 |    493 |    0.5104 |  -0.0249 |   0.7367 |     0.5243 |         0.5314 |  0      |            1 |       0      |
| side     | pred_epa_elo_resid |     1 |    359 |    0.5043 |  -0.0362 |   0.7833 |     0.5738 |         0.5265 |  0      |            1 |       0      |
| side     | pred_epa_elo_resid |     2 |     27 |    0.2963 |  -0.4343 |   0.9952 |     0.3889 |         0.5556 |  0.1719 |            1 |       0.8594 |
| side     | pred_epa_elo_resid |     3 |      0 |  nan      | nan      | nan      |   nan      |       nan      |  1      |            1 |       1      |
| total    | pred_tot_raw       |     1 |   1299 |    0.5109 |  -0.0244 |   0.8303 |     0.6878 |         0.6059 |  0      |            1 |       0      |
| total    | pred_tot_raw       |     2 |    914 |    0.5316 |   0.0146 |   0.3324 |     0.7057 |         0.6302 |  0      |            1 |       0      |
| total    | pred_tot_raw       |     3 |    619 |    0.5459 |   0.0416 |   0.1463 |     0.7714 |         0.6462 |  0      |            1 |       0      |
| total    | pred_tot_resid     |     1 |    611 |    0.5108 |  -0.0245 |   0.7521 |     0.8682 |         0.5876 |  0      |            1 |       0      |
| total    | pred_tot_resid     |     2 |     80 |    0.4557 |  -0.1284 |   0.9073 |     0.2625 |         0.5125 |  0.0273 |            1 |       0.1641 |
| total    | pred_tot_resid     |     3 |      0 |  nan      | nan      | nan      |   nan      |       nan      |  1      |            1 |       1      |

## Line shopping: extra points from the best book vs the median book (Tuesday)
| side   |   avg_extra_pts_vs_consensus |
|:-------|-----------------------------:|
| home   |                        0.341 |
| away   |                        0.682 |
| over   |                        0.969 |
| under  |                        0.34  |

## By season — highest-CLV config (total pred_tot_resid thr 1.0; chosen after the fact)
|   season |   bets |    roi |   mean_clv |
|---------:|-------:|-------:|-----------:|
|     2020 |     96 |  0.214 |      3.573 |
|     2021 |     78 | -0.155 |      0.16  |
|     2022 |     90 | -0.067 |      0.217 |
|     2023 |    110 | -0.122 |      0.586 |
|     2024 |    107 | -0.134 |      0.411 |
|     2025 |     76 |  0.055 |      0.289 |
|     2026 |     54 |  0.114 |      0.463 |
