"""Strait of Hormuz weekly transits (Kalshi KXHORMUZWEEKLY, settles on IMF PortWatch daily counts summed Mon-Sun).
Forecast next week's total from past weekly totals: EW level (half-life hl weeks) x empirical log-ratio residuals
(expanding window, crisis regime only: weeks since 2026-03-08). Backtest log-loss on every threshold 5..50 and
compare to Kalshi at a fixed pre-release time (Monday 20:00 UTC -- week over, no PortWatch data yet).
  python3 politics/src/hormuz.py            -> reports/hormuz.md + current-week fair prices
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "eda/src"))
from fetch import API, get, settled, ts  # noqa: E402

START = "2026-03-08"


def weekly():
    d = pd.read_parquet(ROOT / "data/portwatch.parquet")
    h = d[d.portid == "chokepoint6"].set_index("date").n_total
    return h.resample("W-SUN").sum()


def forecast(w, upto, hl, min_res=8):
    """Predictive sample of total for the week after `upto` using weeks <= upto."""
    past = w[START:upto]
    lam = np.log(past + 1).ewm(halflife=hl).mean()
    res = (np.log(past + 1) - lam.shift(1)).dropna()
    if len(res) < min_res:
        return None
    return np.exp(lam.iloc[-1] + res.values) - 1


def p_above(sample, k):
    return float((sample > k).mean()) if sample is not None else np.nan


def backtest(w, hl):
    out = []
    for t in w[START:].index[:-1]:
        s = forecast(w, t, hl)
        if s is None:
            continue
        y = w[t + pd.Timedelta(days=7)]
        for k in range(5, 51, 1):
            p = np.clip(p_above(s, k), 0.02, 0.98)
            out.append(dict(week=t + pd.Timedelta(days=7), k=k, p=p, y=int(y > k)))
    return pd.DataFrame(out)


def ll(p, y):
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def kalshi_quotes():
    rows = []
    for m in settled("KXHORMUZWEEKLY"):
        ev = m["event_ticker"]; close = ts(m["close_time"])
        cut = close - int(16 * 3600) if close % 86400 >= 13 * 3600 else close - 17 * 3600   # Monday ~21:00 UTC
        rows.append(dict(ev=ev, ticker=m["ticker"], k=float(m["ticker"].split("-T")[-1]), result=int(m["result"] == "yes"), cut=cut))
    d = pd.DataFrame(rows); q = []
    for ev, z in d.groupby("ev"):
        cut = z.cut.iloc[0]
        c = get(f"{API}/series/KXHORMUZWEEKLY/events/{ev}/candlesticks?start_ts={cut - 3 * 86400}&end_ts={cut}&period_interval=60")
        for tk, cs in zip(c.get("market_tickers", []), c.get("market_candlesticks", [])):
            cs = [x for x in cs if x["end_period_ts"] <= cut]
            if cs:
                b, a = cs[-1]["yes_bid"].get("close_dollars"), cs[-1]["yes_ask"].get("close_dollars")
                if b and a:
                    q.append(dict(ticker=tk, bid=float(b), ask=float(a)))
    d = d.merge(pd.DataFrame(q), on="ticker")
    d["week"] = pd.to_datetime(d.ev.str.split("-").str[1], format="%y%b%d")
    return d


def main():
    w = weekly()
    md = ["# Strait of Hormuz weekly transits: model vs Kalshi", "", "Weekly totals since Aug:", "",
          w["2026-08-01":].to_frame("transits").T.to_markdown(), ""]
    rows = []
    for hl in (1, 2, 3, 4, 6, 10):
        b = backtest(w, hl)
        rows.append(dict(hl=hl, n=len(b), weeks=b.week.nunique(), logloss=ll(b.p, b.y)))
    t = pd.DataFrame(rows); best = int(t.sort_values("logloss").iloc[0].hl)
    md += ["## Model half-life (all crisis weeks, thresholds 5-50)", "", t.round(4).to_markdown(index=False), f"chosen hl={best}", ""]
    b = backtest(w, best)
    k = kalshi_quotes().merge(b[["week", "k", "p"]], on=["week", "k"], how="left").dropna(subset=["p"])
    k["mid"] = (k.bid + k.ask) / 2
    md += [f"## Same markets, Kalshi Monday-evening quote vs model ({len(k)} markets, {k.ev.nunique()} weeks)", "",
           f"log-loss Kalshi mid {ll(k.mid.clip(.01, .99), k.result):.4f} | model {ll(k.p, k.result):.4f}", ""]
    tr = []
    for r in k.itertuples():
        for side, price, p, win in (("YES", r.ask, r.p, r.result), ("NO", 1 - r.bid, 1 - r.p, 1 - r.result)):
            c = price + np.ceil(0.07 * price * (1 - price) * 100) / 100
            if p - c >= 0.05 and 0.03 <= price <= 0.97:
                tr.append(dict(week=r.week.date(), k=r.k, side=side, price=price, model=round(p, 3), pnl=win - c, cost=c))
    tr = pd.DataFrame(tr)
    if len(tr):
        md += [f"Bets at 5%+ model edge: {len(tr)}, ROI {tr.pnl.sum() / tr.cost.sum():+.3f}", "", tr.round(3).to_markdown(index=False), ""]
    # current week fair prices
    last = w.index[-1]; s = forecast(w, last, best)
    nxt = (last + pd.Timedelta(days=7)).date()
    cur = pd.DataFrame(dict(k=[5, 10, 12, 13, 14, 15, 17, 20, 23, 25, 27, 30], fair=[p_above(s, x) for x in [5, 10, 12, 13, 14, 15, 17, 20, 23, 25, 27, 30]]))
    md += [f"## Fair 'Above k' for the week ending {nxt} (data through {last.date()})", "", f"median forecast {np.median(s):.1f}", "",
           cur.round(3).to_markdown(index=False), ""]
    (ROOT / "reports/hormuz.md").write_text("\n".join(md)); print("\n".join(md))


if __name__ == "__main__":
    main()
