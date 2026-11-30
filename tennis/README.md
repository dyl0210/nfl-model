# Tennis model

Same playbook as the NFL model (see ../README.md): free data with real odds, simple baseline first,
leak-free walk-forward tests, independent audit, forward/paper testing, metrics beyond ROI.

## Data
- **Valuebet Tennis** (valuebetennis.com, CC BY 4.0): every ATP/WTA singles match since 2021 (ITF to
  Grand Slam) with Pinnacle **opening and closing** odds and the winner. `python3 src/data.py refresh`
- **Jeff Sackmann's match archive** (mirror: Aneeshers/tennis-sackmann-archive, CC BY-NC-SA 4.0,
  non-commercial): ATP/WTA results 2000-2026 for long-history Elo. The original GitHub repo is gone.
- **Kalshi public API**: settled tennis match markets + hourly price history (`src/kalshi_hist.py`).

## Pipeline
```
python3 src/eda.py               # market efficiency, favourite-longshot bias, line movement
python3 src/backtest.py          # tune 2021+ surface Elo on 2022-23 -> data/with_elo.parquet
python3 src/evaluate.py          # Elo vs Pinnacle, bets at opening odds, CLV  -> reports/summary.md
python3 src/long_elo.py          # long-history (2000-) surface Elo
python3 src/evaluate2.py         # long Elo vs Pinnacle -> reports/summary_long_elo.md
python3 src/kalshi_hist.py       # Kalshi settled tennis markets + pre-match prices
python3 src/kalshi_vs_pinnacle.py  # Kalshi vs Pinnacle backtest -> reports/kalshi_vs_pinnacle.md
```
