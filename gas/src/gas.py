"""AAA gas price daily markets (KXAAAGASD national + KXAAAGASD<ST> states): is tomorrow's AAA average predictable
better than Kalshi prices it?

Realized AAA value per day is recovered from the settled ladder (bracketed to 0.5c). Market for day D opens ~13:00 UTC
on D-1 (AAA's D-1 value already public) and closes 04:59 UTC on D. Model: daily change dv_D = a + b*dv_{D-1} + c*dv_{D-2}
(fit on past days only, expanding window, per series), residuals -> empirical distribution -> P(v_D > strike).
Kalshi quote: hourly candle at QUOTE_H hours after the open.
  python3 gas/src/gas.py   -> gas/reports/gas.md
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "eda/src"))
from fetch import API, get, ts  # noqa: E402

RAW = ROOT / "data/raw"
QUOTES_H = (1, 6, 10)       # hours after open: 14:00, 19:00, 23:00 UTC


def realized(d):
    out = {}
    for (s, dt), z in d.groupby(["series", "date"]):
        y = z[z.result == "yes"].floor.max(); n = z[z.result == "no"].floor.min()
        if pd.notna(y) and pd.notna(n) and n > y:
            out[(s, dt)] = (y + n) / 2
        elif pd.notna(y) and pd.isna(n):
            out[(s, dt)] = y + 0.0025
        elif pd.notna(n) and pd.isna(y):
            out[(s, dt)] = n - 0.0025
    v = pd.Series(out); v.index.names = ["series", "date"]
    return v


def model_probs(v, min_n=12):
    """For each (series, date): predictive mean and residual sample using only earlier days."""
    res = {}
    for s, x in v.groupby(level=0):
        x = x.droplevel(0).sort_index().asfreq("D")
        dv = x.diff()
        for i in range(len(x)):
            D = x.index[i]
            past = dv.iloc[:i].dropna()
            if len(past) < min_n or pd.isna(x.iloc[i - 1]) if i else True:
                continue
            X = pd.concat([past.shift(1), past.shift(2)], axis=1).dropna(); y = past.loc[X.index]
            if len(y) < min_n:
                continue
            A = np.c_[np.ones(len(X)), X.values]; beta, *_ = np.linalg.lstsq(A, y.values, rcond=None)
            resid = y.values - A @ beta
            l1, l2 = dv.iloc[i - 1], dv.iloc[i - 2] if i >= 2 else 0.0
            if pd.isna(l1) or pd.isna(l2):
                continue
            mu = x.iloc[i - 1] + beta[0] + beta[1] * l1 + beta[2] * l2
            res[(s, D)] = (mu, resid)
    return res


def candles(series, ev, a, b):
    f = RAW / series / f"{ev}.json"
    if f.exists():
        return json.loads(f.read_text())
    c = get(f"{API}/series/{series}/events/{ev}/candlesticks?start_ts={a}&end_ts={b}&period_interval=60")
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(c)); time.sleep(0.1)
    return c


def fee(p):
    return np.ceil(0.07 * p * (1 - p) * 100) / 100


def main(series_filter=None):
    d = pd.read_parquet(ROOT / "data/settled.parquet")
    d = d[d.series.str.startswith("KXAAAGASD")]
    if series_filter:
        d = d[d.series.isin(series_filter)]
    d["date"] = pd.to_datetime(d.event.str.split("-").str[1], format="%y%b%d", errors="coerce")
    d = d.dropna(subset=["date", "floor"])
    v = realized(d); mp = model_probs(v)
    rows = []
    for (s, ev), z in d.groupby(["series", "event"]):
        D = z.date.iloc[0]
        if (s, D) not in mp:
            continue
        mu, resid = mp[(s, D)]
        o, c_ = ts(z.open.min()), ts(z.close.max())
        c = candles(s, ev, o, c_)
        ser = dict(zip(c.get("market_tickers", []), c.get("market_candlesticks", [])))
        for m in z.itertuples():
            p = float(np.clip(((mu + resid) > m.floor).mean(), 0.01, 0.99))
            for h in QUOTES_H:
                cut = o + h * 3600
                cs = [x for x in ser.get(m.ticker, []) if x["end_period_ts"] <= cut]
                if not cs:
                    continue
                b, a = cs[-1]["yes_bid"].get("close_dollars"), cs[-1]["yes_ask"].get("close_dollars")
                if not (b and a):
                    continue
                b, a = float(b), float(a)
                if a - b > 0.08 or a <= 0.02 or b >= 0.98:
                    continue
                rows.append(dict(series=s, date=D, h=h, k=m.floor, model=p, bid=b, ask=a, won=int(m.result == "yes"), mu=mu))
    q = pd.DataFrame(rows); q.to_parquet(ROOT / "data/backtest.parquet")
    ll = lambda p, y: float(-np.mean(y * np.log(np.clip(p, .01, .99)) + (1 - y) * np.log(1 - np.clip(p, .01, .99))))
    md = ["# AAA gas daily markets: AR(2) change model vs Kalshi", "", f"{len(q)} quotes, {q.series.nunique()} series, "
          f"{q.date.nunique()} days ({q.date.min().date()} .. {q.date.max().date()})", ""]
    rr = []
    for h in QUOTES_H:
        z = q[q.h == h]; mid = (z.bid + z.ask) / 2
        rr.append(dict(hours_after_open=h, n=len(z), ll_kalshi=ll(mid, z.won), ll_model=ll(z.model, z.won)))
    md += ["## Log-loss (lower = better)", "", pd.DataFrame(rr).round(4).to_markdown(index=False), ""]
    half = q.date.median(); br = []
    for h in QUOTES_H:
        for thr in (0.03, 0.06, 0.10):
            for per, z in (("1st half", q[(q.h == h) & (q.date < half)]), ("2nd half", q[(q.h == h) & (q.date >= half)]), ("all", q[q.h == h])):
                t = []
                for r in z.itertuples():
                    for price, p, w in ((r.ask, r.model, r.won), (1 - r.bid, 1 - r.model, 1 - r.won)):
                        cst = price + fee(price)
                        if p - cst >= thr and 0.05 <= price <= 0.95:
                            t.append((f"{r.series}{r.date}", cst, w - cst))
                t = pd.DataFrame(t, columns=["ev", "c", "p"])
                if len(t) < 10:
                    br.append(dict(h=h, thr=thr, period=per, bets=len(t))); continue
                g = t.groupby("ev").agg(p=("p", "sum"), c=("c", "sum"))
                idx = np.random.default_rng(0).integers(0, len(g), (1000, len(g)))
                bs = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
                br.append(dict(h=h, thr=thr, period=per, bets=len(t), events=len(g), roi=t.p.sum() / t.c.sum(),
                               lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5)))
    md += ["## Taker bets at model edge >= thr (after fees), event-clustered CI", "", pd.DataFrame(br).round(3).to_markdown(index=False), ""]
    by = []
    for s, z in q[q.h == 6].groupby("series"):
        mid = (z.bid + z.ask) / 2
        by.append(dict(series=s, n=len(z), ll_kalshi=ll(mid, z.won), ll_model=ll(z.model, z.won)))
    by = pd.DataFrame(by); by["model_better"] = by.ll_kalshi - by.ll_model
    md += ["## By series (quote 6h after open)", "", by.sort_values("model_better", ascending=False).round(4).to_markdown(index=False), ""]
    (ROOT / "reports/gas.md").write_text("\n".join(md)); print("\n".join(md[:40]))


if __name__ == "__main__":
    main(sys.argv[1:] or None)
