"""Kalshi daily gold / silver / EUR-USD / USD-JPY ladders vs a plain lognormal fair value.

fair P(S_T > K) = N(d2) with zero drift; S0 = Yahoo hourly close at the quote time + basis (Kalshi settle value minus
Yahoo at settle time, trailing median over PREVIOUS events only); sigma = trailing 20-day realized vol of hourly
returns. Range markets: P(lo <= S_T <= hi). Quotes at QUOTE_H hours before close (also the survey's 24h).
  python3 fin/src/ladder.py   -> fin/reports/ladder.md
"""
import json
import sys
import time
from math import erf, log, sqrt
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "eda/src"))
from fetch import API, get, settled, ts  # noqa: E402

SER = {"KXGOLDD": "GC_F", "KXSILVERD": "SI_F", "KXEURUSD": "EURUSD_X", "KXUSDJPY": "JPY_X"}
QUOTE_H = (24, 12, 4)
RAW = ROOT / "data/raw"


def ncdf(x):
    return 0.5 * (1 + erf(x / sqrt(2)))


def px_at(s, t):
    z = s[s.index <= t]
    return float(z.iloc[-1]) if len(z) and (t - z.index[-1]).total_seconds() < 6 * 3600 else np.nan


def main():
    out, md = [], ["# Daily metals/FX ladders: Kalshi vs lognormal fair value", ""]
    for ser, sym in SER.items():
        y = pd.read_parquet(ROOT / f"data/{sym}.parquet").iloc[:, 0]
        r = np.log(y).diff().dropna()
        vol_h = r.rolling(24 * 20, min_periods=24 * 5).std()           # per-hour stdev, trailing
        ms = settled(ser)
        d = pd.DataFrame([dict(event=m["event_ticker"], ticker=m["ticker"], lo=m.get("floor_strike"), hi=m.get("cap_strike"),
                               stype=m.get("strike_type"), won=int(m["result"] == "yes"), close=ts(m["close_time"]),
                               open=ts(m["open_time"])) for m in ms if m.get("result") in ("yes", "no")])
        # realized settle value from 'greater' ladder (or ranges)
        real = {}
        for ev, z in d.groupby("event"):
            g = z[z.stype == "greater"]
            if len(g):
                a = g[g.won == 1].lo.max(); b = g[g.won == 0].lo.min()
                if pd.notna(a) and pd.notna(b):
                    real[ev] = (a + b) / 2
            rg = z[(z.stype == "between") & (z.won == 1)]
            if ev not in real and len(rg):
                real[ev] = (rg.lo.iloc[0] + rg.hi.iloc[0]) / 2
        evs = sorted(d.event.unique(), key=lambda e: d[d.event == e].close.iloc[0])
        basis_hist = []
        for ev in evs:
            z = d[d.event == ev]; T = pd.Timestamp(z.close.max(), unit="s", tz="UTC")
            ytT = px_at(y, T)
            basis = np.median(basis_hist[-10:]) if len(basis_hist) >= 3 else np.nan
            f = RAW / ser / f"{ev}.json"
            if f.exists():
                c = json.loads(f.read_text())
            else:
                c = get(f"{API}/series/{ser}/events/{ev}/candlesticks?start_ts={int(z.open.min())}&end_ts={int(z.close.max())}&period_interval=60")
                f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(c)); time.sleep(0.1)
            cmap = dict(zip(c.get("market_tickers", []), c.get("market_candlesticks", [])))
            for h in QUOTE_H:
                tq = T - pd.Timedelta(hours=h)
                s0 = px_at(y, tq); v = vol_h[vol_h.index <= tq]
                if np.isnan(basis) or np.isnan(s0) or not len(v):
                    continue
                sig = float(v.iloc[-1]) * sqrt(max(h, 0.5)); F = s0 + basis
                for m in z.itertuples():
                    cs = [x for x in cmap.get(m.ticker, []) if x["end_period_ts"] <= tq.timestamp()]
                    if not cs:
                        continue
                    b, a = cs[-1]["yes_bid"].get("close_dollars"), cs[-1]["yes_ask"].get("close_dollars")
                    if not (b and a):
                        continue
                    b, a = float(b), float(a)
                    if a - b > 0.10 or a <= 0.01 or b >= 0.99:
                        continue
                    P = lambda k: ncdf(log(F / k) / sig - sig / 2)
                    if m.stype == "greater":
                        p = P(m.lo)
                    elif m.stype == "between":
                        p = P(m.lo) - P(m.hi)
                    elif m.stype == "less":
                        p = 1 - P(m.hi)
                    else:
                        continue
                    out.append(dict(series=ser, event=ev, ticker=m.ticker, h=h, stype=m.stype, bid=b, ask=a, model=min(max(p, .005), .995),
                                    won=m.won, F=F, sig=sig, T=T))
            if ev in real and not np.isnan(ytT):
                basis_hist.append(real[ev] - ytT)
        md += [f"{ser}: {len(evs)} events, basis history (Kalshi settle - Yahoo) median {np.median(basis_hist) if basis_hist else np.nan:.4f}"]
    q = pd.DataFrame(out); q.to_parquet(ROOT / "data/ladder_quotes.parquet")
    ll = lambda p, y: float(-np.mean(y * np.log(np.clip(p, .01, .99)) + (1 - y) * np.log(1 - np.clip(p, .01, .99))))
    fee = lambda p: np.ceil(0.07 * p * (1 - p) * 100) / 100
    rows, bets = [], []
    for (ser, h), z in q.groupby(["series", "h"]):
        mid = (z.bid + z.ask) / 2
        rows.append(dict(series=ser, h=h, n=len(z), events=z.event.nunique(), ll_kalshi=ll(mid, z.won), ll_model=ll(z.model, z.won)))
        half = z["T"].median()
        for thr in (0.03, 0.06, 0.10):
            t = []
            for r in z.itertuples():
                for side, price, p, w in (("YES", r.ask, r.model, r.won), ("NO", 1 - r.bid, 1 - r.model, 1 - r.won)):
                    cst = price + fee(price)
                    if p - cst >= thr and 0.03 <= price <= 0.97:
                        t.append(dict(event=r.event, T=r.T, side=side, cost=cst, pnl=w - cst))
            t = pd.DataFrame(t)
            if len(t) < 10:
                continue
            g = t.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
            idx = np.random.default_rng(0).integers(0, len(g), (1000, len(g)))
            bs = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
            h1, h2 = t[t["T"] < half], t[t["T"] >= half]
            bets.append(dict(series=ser, h=h, thr=thr, bets=len(t), events=len(g), roi=t.pnl.sum() / t.cost.sum(),
                             lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5),
                             roi_h1=h1.pnl.sum() / h1.cost.sum() if len(h1) else np.nan, roi_h2=h2.pnl.sum() / h2.cost.sum() if len(h2) else np.nan))
    md += ["", "## Log-loss (lower = better)", "", pd.DataFrame(rows).round(4).to_markdown(index=False), "",
           "## Taker bets at model edge >= thr (after fees)", "", pd.DataFrame(bets).round(3).to_markdown(index=False), ""]
    (ROOT / "reports/ladder.md").write_text("\n".join(md)); print("\n".join(md))


if __name__ == "__main__":
    main()
