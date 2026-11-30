"""PAPER board: women's CBB Kalshi favourites priced 80-90c (the band that made +5% in BOTH halves of
Nov 2026, ~90 bets each; chosen after looking, so this forward log is the real test). No real orders.

  python3 src/fav_board.py log     # list today's/tomorrow's qualifying favourites, append to paper/fav_log.csv
  python3 src/fav_board.py grade   # settle logged picks from Kalshi results, print running ROI
Uses only Kalshi's free public API (no Odds API credits).
"""
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from kalshi_hist import get  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
LOG = ROOT / "paper/fav_log.csv"
LO, HI = 0.80, 0.90


def log():
    ms, cur = [], ""
    for _ in range(10):
        d = get(f"{API}/markets?series_ticker=KXNCAAWBGAME&status=open&limit=1000" + (f"&cursor={cur}" if cur else ""))
        ms += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    now = pd.Timestamp.now(tz="UTC")
    rows = []
    for m in ms:
        a, b = m.get("yes_ask_dollars"), m.get("yes_bid_dollars")
        if not a or not b:
            continue
        a, b = float(a), float(b)
        occ = pd.Timestamp(m.get("occurrence_datetime") or m["close_time"])
        hrs = (occ - now).total_seconds() / 3600
        if LO < a <= HI and a - b <= 0.05 and 0 < hrs < 36:
            rows.append(dict(logged_at=now, ticker=m["ticker"], team=m.get("yes_sub_title"), ask=a, bid=b,
                             cost=a + float(probs.kalshi_fee(a)), listed_start=occ))
    new = pd.DataFrame(rows)
    if LOG.exists() and len(new):
        old = pd.read_csv(LOG)
        new = pd.concat([old, new[~new.ticker.isin(old.ticker)]], ignore_index=True)
    elif LOG.exists():
        new = pd.read_csv(LOG)
    LOG.parent.mkdir(exist_ok=True)
    new.to_csv(LOG, index=False)
    print(pd.DataFrame(rows)[["team", "ask", "listed_start"]].to_string(index=False) if rows else "no qualifying favourites right now")
    print(f"\nlog has {len(new)} picks -> {LOG}")


def grade():
    f = pd.read_csv(LOG)
    res = {}
    for tk in f.ticker:
        res[tk] = get(f"{API}/markets/{tk}").get("market", {}).get("result"); time.sleep(0.3)
    f["result"] = f.ticker.map(res)
    s = f[f.result.isin(["yes", "no"])].copy()
    s["pnl"] = (s.result == "yes").astype(float) - s.cost
    if s.empty:
        print("nothing settled yet"); return
    print(f"settled {len(s)} of {len(f)}: won {(s.result == 'yes').mean():.1%} (avg price {s.ask.mean():.3f}), "
          f"ROI {s.pnl.sum() / s.cost.sum():+.1%}, profit {s.pnl.sum():+.2f} per 1 contract each")
    f.to_csv(ROOT / "paper/fav_graded.csv", index=False)


if __name__ == "__main__":
    {"log": log, "grade": grade}[sys.argv[1]]()
