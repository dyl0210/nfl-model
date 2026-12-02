"""Scan every OPEN Kalshi politics/elections event for structural mispricing (no model needed):
  - mutually-exclusive events whose YES asks sum < 1 (buy all YES) or YES bids sum > 1 (buy all NO)
  - ladders ("at least N", "above N") whose prices are not monotone
  - cheap long-shot YES in liquid events (historically overpriced -> NO candidates) and the biggest-volume books
  python3 politics/src/scan_open.py   -> politics/reports/open_scan.md
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "eda/src"))
from fetch import API, get  # noqa: E402

CATS = {"Politics", "Elections", "World", "Economics"}


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def main():
    evs, cur = [], ""
    for _ in range(200):
        d = get(f"{API}/events?status=open&with_nested_markets=true&limit=200" + (f"&cursor={cur}" if cur else ""))
        evs += [e for e in d.get("events", []) if e.get("category") in CATS]
        cur = d.get("cursor")
        if not cur or not d.get("events"):
            break
    rows = []
    for e in evs:
        for m in e.get("markets", []):
            if m.get("status") not in ("active", "open"):
                continue
            rows.append(dict(cat=e.get("category"), series=e.get("series_ticker"), event=e["event_ticker"], title=e.get("title"),
                             excl=bool(e.get("mutually_exclusive")), ticker=m["ticker"], sub=m.get("yes_sub_title"),
                             bid=f(m.get("yes_bid_dollars")), ask=f(m.get("yes_ask_dollars")), vol=f(m.get("volume_fp")),
                             vol24=f(m.get("volume_24h_fp")), oi=f(m.get("open_interest_fp")), close=m.get("close_time"),
                             floor=m.get("floor_strike"), stype=m.get("strike_type")))
    d = pd.DataFrame(rows)
    d.to_parquet(ROOT / "data/open_scan.parquet")
    md = [f"# Open politics/econ/world markets scan", "", f"{d.event.nunique()} events, {len(d)} markets", ""]

    # 1. mutually exclusive sums
    ex = d[d.excl & d.ask.notna()].groupby("event").agg(title=("title", "first"), n=("ticker", "size"), sum_ask=("ask", "sum"),
                                                          sum_bid=("bid", "sum"), vol=("vol", "sum"))
    arb = ex[((ex.sum_ask < 0.99) | (ex.sum_bid > 1.01)) & (ex.vol > 1000)].sort_values("vol", ascending=False)
    md += ["## Mutually exclusive events: YES asks sum < 1 or bids sum > 1 (before fees)", "",
           arb.round(3).head(30).to_markdown() if len(arb) else "none", ""]

    # 2. ladder monotonicity ("at least"/"above" style)
    bad = []
    for ev, z in d[d.stype.isin(["greater", "greater_or_equal"]) & d.floor.notna()].groupby("event"):
        z = z.sort_values("floor")
        for a, b in zip(z.itertuples(), list(z.itertuples())[1:]):
            if b.bid - a.ask > 0.01:  # higher strike priced above lower strike
                bad.append(dict(event=ev, title=a.title, low=a.sub, low_ask=a.ask, high=b.sub, high_bid=b.bid, vol=z.vol.sum()))
    md += ["## Ladders out of order (higher strike bid > lower strike ask)", "",
           pd.DataFrame(bad).round(3).head(30).to_markdown(index=False) if bad else "none", ""]

    # 3. biggest books and long shots
    big = d.groupby(["series"]).agg(events=("event", "nunique"), mkts=("ticker", "size"), vol=("vol", "sum"), vol24=("vol24", "sum"),
                                     title=("title", "first")).sort_values("vol24", ascending=False).head(40)
    md += ["## Most active series (24h volume)", "", big.round(0).to_markdown(), ""]
    ls = d[(d.ask <= 0.12) & (d.ask >= 0.03) & (d.vol > 20000)].sort_values("vol", ascending=False)
    md += ["## Liquid long shots (YES ask 3-12c, >20k volume) -- NO candidates if long-shot bias holds", "",
           ls[["title", "sub", "bid", "ask", "vol", "close"]].head(40).to_markdown(index=False), ""]
    (ROOT / "reports/open_scan.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
