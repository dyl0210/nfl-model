"""Snapshot every open Kalshi event + its markets (quotes, strikes, mutual exclusivity) to one parquet.
  python3 eda/src/snapshot.py   -> eda/data/snapshot_<UTC timestamp>.parquet  (gitignored data dir)
"""
import sys, time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "tools"))
from bond_all import j, KAPI  # noqa: E402

def main():
    rows, cur = [], ""
    for _ in range(800):
        d = j(f"{KAPI}/events?status=open&with_nested_markets=true&limit=200" + (f"&cursor={cur}" if cur else ""))
        for e in d.get("events", []):
            for m in e.get("markets", []):
                rows.append(dict(event=e["event_ticker"], series=e.get("series_ticker"), title=e.get("title"),
                                 category=e.get("category"), mutex=bool(e.get("mutually_exclusive")),
                                 ticker=m["ticker"], sub=m.get("yes_sub_title"), strike_type=m.get("strike_type"),
                                 floor=m.get("floor_strike"), cap=m.get("cap_strike"),
                                 yb=float(m.get("yes_bid_dollars") or 0), ya=float(m.get("yes_ask_dollars") or 0),
                                 yb_sz=float(m.get("yes_bid_size_fp") or 0), ya_sz=float(m.get("yes_ask_size_fp") or 0),
                                 last=float(m.get("last_price_dollars") or 0), vol=float(m.get("volume_fp") or 0),
                                 vol24=float(m.get("volume_24h_fp") or 0), oi=float(m.get("open_interest_fp") or 0),
                                 close=m.get("close_time"), status=m.get("status")))
        cur = d.get("cursor")
        if not cur or not d.get("events"):
            break
    df = pd.DataFrame(rows)
    out = ROOT / f"data/snapshot_{datetime.now(timezone.utc):%Y%m%dT%H%M}.parquet"
    df.to_parquet(out); print(out, len(df), "markets", df.event.nunique(), "events")

if __name__ == "__main__":
    main()
