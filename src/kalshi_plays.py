"""Kalshi plays: model probabilities vs Kalshi prices, AFTER Kalshi's taker fee.

  ODDS_API_KEY=... python3 src/kalshi_plays.py            # pull fresh odds (6 credits)
  python3 src/kalshi_plays.py --no-pull                    # reuse the last pull
  python3 src/kalshi_plays.py --min-ev 0.03                # stricter play threshold

For every upcoming game with Kalshi prices: spread (both sides), total (both sides) and
moneyline (both sides). The model's expected margin/total comes from the DEV-chosen
models (reports/results.json) anchored on the all-book consensus line; probabilities use
the key-number-aware distribution in probs.py; EV is per $1 after the fee.
Plays with EV >= --min-ev (default 2%) are logged to paper/kalshi_trades.csv (paper only).

Reminder: the backtests found no proven edge. Treat these as paper trades.
"""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import backtest as bt  # noqa: E402
import live_odds  # noqa: E402
import paper  # noqa: E402
import probs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "paper/kalshi_trades.csv"


def main():
    min_ev = float(sys.argv[sys.argv.index("--min-ev") + 1]) if "--min-ev" in sys.argv else 0.02
    if os.environ.get("ODDS_API_KEY") and "--no-pull" not in sys.argv:
        live_odds.pull()
    snap = live_odds.latest()
    games = pd.read_csv(ROOT / "data/games.csv")
    os.environ.pop("BOOKS", None)
    cons = live_odds.lines(snap, games).set_index("game_id")   # consensus across all books
    kal = live_odds.lines(snap[snap.book == "kalshi"], games, books=["kalshi"]).set_index("game_id")
    if kal.empty:
        print("no Kalshi prices in the latest pull"); return

    df = pd.read_parquet(ROOT / "data/features.parquet")
    m = df.game_id.isin(cons.index) & df.result.isna()
    df.loc[m, "spread_line"] = df.loc[m, "game_id"].map(cons.spread)
    df.loc[m, "total_line"] = df.loc[m, "game_id"].map(cons.total)
    side_m, _, tot_m, _ = paper.config()
    up = df.result.isna() & df.spread_line.notna() & df.total_line.notna() & df.game_id.isin(kal.index)
    played = df.result.notna()
    u = df[up].copy()
    u["mu_margin"] = paper._fit_pred(df, played, up, side_m, "result", "spread_line", bt.SIDE_FEATS)
    u["mu_total"] = paper._fit_pred(df, played, up, tot_m, "total", "total_line", {"tot": bt.TOT_FEATS})

    rows = []
    for r in u.itertuples():
        k = kal.loc[r.game_id]
        cands = []
        if pd.notna(k.get("best_home_line")):
            ph, pp, pa = probs.spread_probs(r.mu_margin, k.best_home_line)
            cands.append((f"{r.home} {-k.best_home_line:+g}", "spread", ph, pp, k.best_home_price))
            ph, pp, pa = probs.spread_probs(r.mu_margin, k.best_away_line)
            cands.append((f"{r.away} {k.best_away_line:+g}", "spread", pa, pp, k.best_away_price))
        if pd.notna(k.get("best_over_line")):
            po, pp, pu = probs.total_probs(r.mu_total, k.best_over_line)
            cands.append((f"Over {k.best_over_line:g}", "total", po, pp, k.best_over_price))
            po, pp, pu = probs.total_probs(r.mu_total, k.best_under_line)
            cands.append((f"Under {k.best_under_line:g}", "total", pu, pp, k.best_under_price))
        if pd.notna(k.get("home_ml")):
            pw = probs.home_win_prob(r.mu_margin)
            cands.append((f"{r.home} ML", "moneyline", pw, 0.0, k.home_ml))
            cands.append((f"{r.away} ML", "moneyline", 1 - pw, 0.0, k.away_ml))
        for name, mkt, p_win, p_push, odds in cands:
            if pd.isna(odds):
                continue
            ev, price, fee = probs.kalshi_ev(p_win, p_push, odds)
            rows.append(dict(game_id=r.game_id, kickoff=r.gameday, bet=name, market=mkt,
                             kalshi_odds=int(odds), price_cents=round(price * 100, 1),
                             fee_cents=round(fee * 100, 2), model_prob=round(p_win, 3),
                             breakeven=round(price + fee - p_push * price, 3),
                             ev_after_fee=round(ev, 4),
                             model_margin=round(r.mu_margin, 2), model_total=round(r.mu_total, 2)))
    t = pd.DataFrame(rows).sort_values("ev_after_fee", ascending=False)
    t.to_csv(ROOT / "paper/kalshi_board.csv", index=False)
    # Longshot moneylines (< 20c, i.e. +400 or longer) are where the probability model is
    # least reliable (it slightly overrates big underdogs in the holdout), so they never
    # qualify as plays — they show on the board only.
    t["longshot"] = (t.market == "moneyline") & (t.price_cents < 20)
    plays = t[(t.ev_after_fee >= min_ev) & ~t.longshot].copy()
    print(t.head(25).to_string(index=False))
    print(f"\n{len(plays)} plays with EV >= {min_ev:.0%} after fees (of {len(t)} priced bets)")
    if len(plays):
        plays["logged_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if LOG.exists():
            old = pd.read_csv(LOG)
            plays = plays[~(plays.game_id + plays.bet).isin(old.game_id + old.bet)]
            plays = pd.concat([old, plays], ignore_index=True)
        plays.to_csv(LOG, index=False)


if __name__ == "__main__":
    main()
