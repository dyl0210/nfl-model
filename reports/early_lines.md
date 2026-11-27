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
| side     | pred_elo_resid     |           0.0643 |  0.142  | 0.0072 |      12.6804 |   0.0144 |
| side     | pred_epa_elo_raw   |           0.1092 |  0.0517 | 0      |      12.979  |   0      |
| side     | pred_epa_elo_resid |           0.0789 |  0.14   | 0.001  |      12.6741 |   0.0039 |
| total    | pred_tot_raw       |           0.2171 |  0.0917 | 0      |      13.4689 |   0      |
| total    | pred_tot_resid     |           0.0738 |  0.1155 | 0.002  |      13.2203 |   0.0061 |

## Q2. Betting the best Tuesday number
| market   | model              |   thr |   bets |   win_pct |      roi |    p_roi |   mean_clv |   clv_pos_rate |   p_clv |   p_roi_holm |   p_clv_holm |
|:---------|:-------------------|------:|-------:|----------:|---------:|---------:|-----------:|---------------:|--------:|-------------:|-------------:|
| side     | pred_elo_raw       |     1 |   1268 |    0.5097 |  -0.0262 |   0.8458 |     0.5524 |         0.5197 |  0      |            1 |       0      |
| side     | pred_elo_raw       |     2 |    873 |    0.5047 |  -0.0355 |   0.8747 |     0.5349 |         0.5189 |  0      |            1 |       0      |
| side     | pred_elo_raw       |     3 |    561 |    0.5191 |  -0.0088 |   0.6036 |     0.4813 |         0.5223 |  0      |            1 |       0      |
| side     | pred_elo_resid     |     1 |    267 |    0.4771 |  -0.0875 |   0.9423 |     0.5487 |         0.4494 |  0      |            1 |       0.0002 |
| side     | pred_elo_resid     |     2 |     12 |    0.25   |  -0.5227 |   0.9872 |     1      |         0.6667 |  0.0878 |            1 |       0.4391 |
| side     | pred_elo_resid     |     3 |      0 |  nan      | nan      | nan      |   nan      |       nan      |  1      |            1 |       1      |
| side     | pred_epa_elo_raw   |     1 |   1274 |    0.521  |  -0.0052 |   0.5894 |     0.624  |         0.5557 |  0      |            1 |       0      |
| side     | pred_epa_elo_raw   |     2 |    831 |    0.521  |  -0.0051 |   0.5765 |     0.6793 |         0.5572 |  0      |            1 |       0      |
| side     | pred_epa_elo_raw   |     3 |    493 |    0.5104 |  -0.0249 |   0.7367 |     0.5243 |         0.5314 |  0      |            1 |       0      |
| side     | pred_epa_elo_resid |     1 |    398 |    0.4974 |  -0.0491 |   0.8624 |     0.6822 |         0.5226 |  0      |            1 |       0      |
| side     | pred_epa_elo_resid |     2 |     34 |    0.3824 |  -0.2701 |   0.9662 |     0.2353 |         0.4706 |  0.2421 |            1 |       0.9685 |
| side     | pred_epa_elo_resid |     3 |      1 |    1      |   0.9091 |   0.5238 |    -0.5    |         0      |  1      |            1 |       1      |
| total    | pred_tot_raw       |     1 |   1299 |    0.5109 |  -0.0244 |   0.8303 |     0.6878 |         0.6059 |  0      |            1 |       0      |
| total    | pred_tot_raw       |     2 |    914 |    0.5316 |   0.0146 |   0.3324 |     0.7057 |         0.6302 |  0      |            1 |       0      |
| total    | pred_tot_raw       |     3 |    619 |    0.5459 |   0.0416 |   0.1463 |     0.7714 |         0.6462 |  0      |            1 |       0      |
| total    | pred_tot_resid     |     1 |    511 |    0.5238 |   0      |   0.5179 |     0.6008 |         0.5812 |  0      |            1 |       0      |
| total    | pred_tot_resid     |     2 |     20 |    0.45   |  -0.1409 |   0.8118 |     0.85   |         0.75   |  0.006  |            1 |       0.0359 |
| total    | pred_tot_resid     |     3 |      0 |  nan      | nan      | nan      |   nan      |       nan      |  1      |            1 |       1      |

## Line shopping: extra points from the best book vs the median book (Tuesday)
| side   |   avg_extra_pts_vs_consensus |
|:-------|-----------------------------:|
| home   |                        0.341 |
| away   |                        0.682 |
| over   |                        0.969 |
| under  |                        0.34  |

## By season — highest-CLV config (side pred_elo_resid thr 2.0; chosen after the fact)
|   season |   bets |    roi |   mean_clv |
|---------:|-------:|-------:|-----------:|
|     2020 |      8 | -0.284 |      1.688 |
|     2021 |      3 | -1     |     -0.333 |
|     2022 |      1 | -1     |     -0.5   |
