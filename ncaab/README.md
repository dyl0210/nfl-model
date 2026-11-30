# Men's college basketball model

Same playbook as the NFL and tennis models.

## Data
- **Results + box scores**: sportsdataverse/hoopR-mbb-data (ESPN), seasons 2015-2027 (`src/data.py`).
- **Market lines**: The Odds API historical, one 10 AM ET snapshot per game day, 2024-25 to now
  (`src/odds_history.py`, ~20 credits/day; needs ODDS_API_KEY in the environment, never in the repo).

## Model
`src/ratings.py`: leak-free KenPom-style adjusted offensive/defensive efficiency + tempo, re-solved every
game day from earlier games only, recency-weighted, with home court and a preseason prior from last season.
Games against non-D-I teams are excluded.

## Result (reports/summary.md)
The 10 AM market line beats the model (MAE 8.8-9.0 vs 9.4-9.7). Holdout 2025-26 at -110:
spreads -4.9% (1,376 bets), totals -4.1% (2,104 bets). No edge from public efficiency ratings.
