# NHL extra-feature ablation (fit 2024-25, HOLD = 2025-26+; NLL of regulation score)

| step        |   train |    hold | kept   |    beta |
|:------------|--------:|--------:|:-------|--------:|
| base        | 3.84564 | 3.81115 | True   | nan     |
| +missing_xg | 3.84555 | 3.81059 | False  |   0.064 |
| +travel     | 3.84563 | 3.81114 | False  |  -0.002 |
| +tz         | 3.84531 | 3.81172 | True   |  -0.014 |
| +density    | 3.84509 | 3.81229 | True   |   0.018 |
| +gk_load    | 3.84467 | 3.81275 | True   |   0.036 |