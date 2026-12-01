"""Closing-line value (CLV) tracker for every real position and paper pick.

CLV = (closing price of the side we took) - (price we paid). Positive CLV means the market moved toward us after
we bet; consistently positive CLV is the fastest evidence that an edge is real (long before win/loss records mean
anything). "Closing" = last pre-start quote for game markets (same cutoffs as eda/src/fetch.py), or the CURRENT
mid for markets still open (season futures: running CLV).

Sources:  futures/positions.csv (real NFL futures), futures/paper_picks.csv (paper recs), wcbb/paper/real_orders.csv (real), wcbb/paper/fav_log.csv (paper),
          nba/bot/logs/actions_*.csv (paper steals orders)
  python3 tracking/clv.py      -> tracking/clv_report.csv + printed summary by strategy
"""
import datetime as dt
import glob
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.elections.kalshi.com/trade-api/v2"


def get(u):
    for a in range(6):
        try:
            return json.load(urllib.request.urlopen(u, timeout=30))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(2 * (a + 1)); continue
            return {}
        except Exception:
            time.sleep(2)
    return {}


def ts(s):
    return int(pd.Timestamp(s).timestamp())


def cutoff(m):
    """Pre-start cutoff for game-type markets (None = still-open future: use current quote)."""
    t = m["ticker"]
    close = ts(m["close_time"])
    if t.startswith(("KXNCAAWB", "KXNCAAMB")):
        return close - 3 * 3600
    if t.startswith(("KXNBA", "KXNHL")):
        return close - int(3.5 * 3600)
    return None


def closing_yes_mid(ticker, cache={}):
    if ticker in cache:
        return cache[ticker]
    m = get(f"{API}/markets/{ticker}").get("market", {})
    if not m:
        cache[ticker] = (np.nan, None, None); return cache[ticker]
    status, result = m.get("status"), m.get("result")
    cut = cutoff(m)
    if cut is None or (status in ("active", "open") and time.time() < cut):
        b, a = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
        mid = (a + b) / 2 if a and b and a < 1 else np.nan
        cache[ticker] = (mid, status, result); return cache[ticker]
    ser = m["event_ticker"].split("-")[0]
    c = get(f"{API}/series/{ser}/markets/{ticker}/candlesticks?start_ts={cut - 2 * 86400}&end_ts={cut}&period_interval=60")
    cs = [x for x in c.get("candlesticks", []) if x["end_period_ts"] <= cut]
    mid = np.nan
    if cs:
        b, a = cs[-1].get("yes_bid", {}).get("close_dollars"), cs[-1].get("yes_ask", {}).get("close_dollars")
        if b and a:
            mid = (float(a) + float(b)) / 2
    cache[ticker] = (mid, status, result)
    time.sleep(0.2)
    return cache[ticker]


def rows():
    out = []
    f = ROOT / "futures/positions.csv"
    if f.exists():
        for r in pd.read_csv(f).itertuples():
            tk = r.market.split(" ")[0]
            out.append(dict(strategy="NFL futures (real)", ticker=tk, side=r.side, entry=float(r.entry_price_assumed), label=r.market))
    f = ROOT / "futures/paper_picks.csv"
    if f.exists():
        for r in pd.read_csv(f).itertuples():
            out.append(dict(strategy=r.strategy, ticker=r.ticker, side=r.side, entry=float(r.entry), label=r.label))
    f = ROOT / "wcbb/paper/fav_log.csv"
    if f.exists():
        for r in pd.read_csv(f).itertuples():
            out.append(dict(strategy="WCBB 80-90c favs (paper)", ticker=r.ticker, side="YES", entry=float(r.ask), label=r.team))
    for f in sorted(glob.glob(str(ROOT / "nba/bot/logs/actions_*.csv"))):
        a = pd.read_csv(f)
        for r in a[a.action == "post"].drop_duplicates("ticker").itertuples():
            out.append(dict(strategy=f"NBA steals bot ({r.mode.lower()})", ticker=r.ticker, side="NO", entry=r.no_cents / 100,
                            label=getattr(r, "market", r.ticker)))
    return pd.DataFrame(out)


def main():
    d = rows()
    res = []
    for r in d.itertuples():
        mid, status, result = closing_yes_mid(r.ticker)
        close_side = mid if r.side == "YES" else (1 - mid if mid == mid else np.nan)
        pnl = None
        if result in ("yes", "no"):
            pnl = (1.0 if (result == "yes") == (r.side == "YES") else 0.0) - r.entry
        res.append(dict(r._asdict(), close=close_side, clv=close_side - r.entry if close_side == close_side else np.nan,
                        status=status, result=result, pnl_per_contract=pnl))
    x = pd.DataFrame(res).drop(columns=["Index"])
    (ROOT / "tracking").mkdir(exist_ok=True)
    x.to_csv(ROOT / "tracking/clv_report.csv", index=False)
    pd.set_option("display.width", 200)
    print(x[["strategy", "label", "side", "entry", "close", "clv", "status", "result"]].round(3).to_string(index=False))
    s = x.groupby("strategy").agg(n=("clv", "size"), with_close=("clv", "count"), avg_clv=("clv", "mean"),
                                  beat_close=("clv", lambda v: (v > 0).mean()), settled=("pnl_per_contract", "count"),
                                  pnl=("pnl_per_contract", "sum"))
    print("\n", s.round(3).to_string())


if __name__ == "__main__":
    main()
