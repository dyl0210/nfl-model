# Long-Elo disagreement bets vs a matched zero-skill baseline

Excess = this bet minus the average opening-price bet with the same odds band and tour level.

## DEV 2022-23
|   gap |   bets |     roi |     clv |   excess_clv | excess_clv_ci      |   excess_roi | excess_roi_ci      |
|------:|-------:|--------:|--------:|-------------:|:-------------------|-------------:|:-------------------|
|  0.05 |  30348 | -0.1024 | -0.0705 |       0.0072 | [+0.0058, +0.0086] |      -0.02   | [-0.0325, -0.0075] |
|  0.1  |  12864 | -0.1075 | -0.0687 |       0.0137 | [+0.0112, +0.0162] |      -0.0196 | [-0.0407, +0.0029] |
|  0.15 |   4742 | -0.1275 | -0.0638 |       0.0229 | [+0.0180, +0.0277] |      -0.0341 | [-0.0715, +0.0061] |
|  0.2  |   1762 | -0.1445 | -0.0554 |       0.0352 | [+0.0263, +0.0465] |      -0.0451 | [-0.1099, +0.0199] |

## HOLD 2024-26 (scored once, gap ≥ 0.20)
|   bets |     roi |    clv |   excess_clv | excess_clv_ci      |   excess_roi | excess_roi_ci      |
|-------:|--------:|-------:|-------------:|:-------------------|-------------:|:-------------------|
|   4615 | -0.0908 | -0.061 |       0.0288 | [+0.0227, +0.0356] |        0.006 | [-0.0345, +0.0503] |

Reading: positive excess CLV = the line moves toward Elo more than chance; excess ROI ≈ 0 = results don't follow, i.e. the close over-reacts. Raw ROI and CLV are negative because of the margin.