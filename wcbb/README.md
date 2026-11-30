# Women's college basketball model

Goal: beat Kalshi's women's CBB markets, where sharp books post less, so Kalshi has less to copy.
Reuses the men's pipeline (../ncaab) with women's data.

- `src/data.py`: results + box scores from sportsdataverse/wehoop-wbb-data (ESPN), 2015-2027.
- `src/ratings.py`: leak-free adjusted efficiency + tempo ratings, re-solved each game day.
  Margin MAE 10.4 (2016+); win probability = Phi(margin / 11.5) (best log-loss on 2024-26).
- `src/kalshi_hist.py game`: Kalshi KXNCAAWBGAME settled markets, leak-safe pre-tip prices.
- `src/kalshi_direct.py`: model vs Kalshi directly (accuracy, added information, betting, price bands).
