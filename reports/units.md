# Unit-grade features (run O/D, pass pro/rush) — experiment

Negative dm_t = first model more accurate. Unit grades are EW ratings from play-by-play (stuff rate, explosive runs/passes, sack & QB-hit rates, early-down pass EPA).

## DEV 2010-21
| compare                               |   rmse_a |   rmse_b |    dm_t |      p |
|:--------------------------------------|---------:|---------:|--------:|-------:|
| pred_units_raw vs pred_base_raw       |  13.5718 |  13.549  |  1.4238 | 0.1546 |
| pred_units_resid vs pred_base_resid   |  13.3015 |  13.2832 |  1.2968 | 0.1948 |
| pred_units_resid vs spread_line       |  13.3015 |  13.2511 |  1.7101 | 0.0873 |
| pred_tunits_raw vs pred_tbase_raw     |  13.6058 |  13.6069 | -0.0876 | 0.9302 |
| pred_tunits_resid vs pred_tbase_resid |  13.3312 |  13.3102 |  3.2814 | 0.001  |
| pred_tunits_resid vs total_line       |  13.3312 |  13.3177 |  0.6654 | 0.5059 |

## HOLD 2022-26
| compare                               |   rmse_a |   rmse_b |    dm_t |      p |
|:--------------------------------------|---------:|---------:|--------:|-------:|
| pred_units_raw vs pred_base_raw       |  12.7265 |  12.7312 | -0.2848 | 0.7759 |
| pred_units_resid vs pred_base_resid   |  12.3804 |  12.3743 |  0.5288 | 0.597  |
| pred_units_resid vs spread_line       |  12.3804 |  12.3477 |  1.365  | 0.1725 |
| pred_tunits_raw vs pred_tbase_raw     |  13.4321 |  13.428  |  0.1902 | 0.8492 |
| pred_tunits_resid vs pred_tbase_resid |  13.0837 |  13.0788 |  0.7444 | 0.4568 |
| pred_tunits_resid vs total_line       |  13.0837 |  13.0659 |  0.6875 | 0.4919 |

## Tuesday line → close: does model edge predict the move? (2020-26)
| model     |   games |   r_edge_vs_move |   slope |   p |    rmse |
|:----------|--------:|-----------------:|--------:|----:|--------:|
| base_raw  |    1746 |           0.1092 |  0.0517 |   0 | 12.979  |
| units_raw |    1746 |           0.1173 |  0.0551 |   0 | 12.9771 |
