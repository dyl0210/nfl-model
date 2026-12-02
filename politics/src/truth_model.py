"""Trump Truth Social post-count markets (Kalshi KXTRUTHSOCIAL weekly Sun-Sat, KXTRUTHSOCIALD daily, ET days).
Counts come from the public archive (politics/data/truth_times.parquet), which matched Kalshi's settled brackets
exactly for every day checked (Nov 22 - Dec 1).

Model at time t (all from data before t):
  known = posts so far in the window
  rate  = exponentially weighted posts/hour over the past (half-life HL days)
  remaining ~ rate * hours_left * R,  R = empirical ratio (actual / rate*hours) of past windows of the same length
  P(total in bracket) from the sampled distribution.
Backtest vs Kalshi hourly quotes at several points in each window; taker fees; split halves.
  python3 politics/src/truth_model.py [now]   -> politics/reports/truth_model.md  (+ current fair prices)
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "eda/src"))
from fetch import API, get, settled, ts  # noqa: E402

ET = "America/New_York"
HL_DAYS = 7


def hourly():
    t = pd.read_parquet(ROOT / "data/truth_times.parquet").t
    t = t[t >= "2026-04-18"].dt.tz_convert(ET)          # older stamps are quoted posts embedded on pages
    h = pd.Series(1, index=t).resample("h").sum()
    full = pd.date_range(h.index.min().floor("D"), pd.Timestamp.now(tz=ET).floor("h"), freq="h")
    return h.reindex(full, fill_value=0)


def rate_at(h, t, hl=HL_DAYS):
    past = h[h.index < t].tail(24 * 90)
    w = 0.5 ** (np.asarray((t - past.index).total_seconds()) / 86400 / hl)
    return float((past.values * w).sum() / w.sum())          # posts per hour


def ratio_sample(h, t, hours, hl=HL_DAYS, step=24):
    """Empirical actual/expected for past windows of `hours` length that ended before t."""
    out = []
    starts = pd.date_range(h.index.min() + pd.Timedelta(days=21), t - pd.Timedelta(hours=hours), freq=f"{step}h")
    for s in starts[-150:]:
        r = rate_at(h, s, hl)
        if r > 0:
            out.append(h[(h.index >= s) & (h.index < s + pd.Timedelta(hours=hours))].sum() / (r * hours))
    return np.array(out)


def bracket_p(sample, lo, hi):
    return float(((sample >= lo) & (sample <= hi)).mean())


def parse(m):
    st, f, c = m.get("strike_type"), m.get("floor_strike"), m.get("cap_strike")
    if st == "less":
        return 0, c - 1
    if st == "greater":
        return f + 1, 10 ** 6
    if st == "between":
        return f, c
    sub = m.get("yes_sub_title") or ""
    if "-" in sub:
        a, b = sub.split("-"); return int(a), int(b)
    return None


def window(ev_ticker, series):
    d = pd.Timestamp(pd.to_datetime(ev_ticker.split("-")[1], format="%y%b%d")).tz_localize(ET)
    if series == "KXTRUTHSOCIALD":
        return d, d + pd.Timedelta(days=1)
    return d - pd.Timedelta(days=6), d + pd.Timedelta(days=1)       # Sun..Sat ending on the ticker date


def backtest():
    h = hourly()
    fee = lambda p: np.ceil(0.07 * p * (1 - p) * 100) / 100
    rows = []
    for series, snaps in (("KXTRUTHSOCIAL", (24, 72, 120)), ("KXTRUTHSOCIALD", (8, 14, 20))):   # hours into the window
        ms = settled(series)
        by = {}
        for m in ms:
            by.setdefault(m["event_ticker"], []).append(m)
        for ev, mm in by.items():
            a, b = window(ev, series)
            if a < h.index.min() + pd.Timedelta(days=30):
                continue
            f = ROOT / "data/raw" / f"{ev}.json"
            if f.exists():
                c = json.loads(f.read_text())
            else:
                c = get(f"{API}/series/{series}/events/{ev}/candlesticks?start_ts={int(a.timestamp())}&end_ts={int(b.timestamp())}&period_interval=60")
                f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(c)); time.sleep(0.1)
            cm = dict(zip(c.get("market_tickers", []), c.get("market_candlesticks", [])))
            for hrs in snaps:
                t = a + pd.Timedelta(hours=hrs)
                known = h[(h.index >= a) & (h.index < t)].sum()
                left = (b - t).total_seconds() / 3600
                r = rate_at(h, t); R = ratio_sample(h, t, int(round(left)))
                if len(R) < 30:
                    continue
                samp = known + r * left * R
                samp = np.floor(samp + np.random.default_rng(0).random(len(samp)))    # integerize
                for m in mm:
                    br = parse(m)
                    if not br:
                        continue
                    cs = [x for x in cm.get(m["ticker"], []) if x["end_period_ts"] <= t.timestamp()]
                    if not cs:
                        continue
                    bid, ask = cs[-1]["yes_bid"].get("close_dollars"), cs[-1]["yes_ask"].get("close_dollars")
                    if not (bid and ask):
                        continue
                    bid, ask = float(bid), float(ask)
                    if ask - bid > 0.10:
                        continue
                    p = min(max(bracket_p(samp, *br), 0.01), 0.99)
                    rows.append(dict(series=series, event=ev, hrs=hrs, sub=m["yes_sub_title"], bid=bid, ask=ask, model=p,
                                     won=int(m["result"] == "yes"), t=t, known=known))
    q = pd.DataFrame(rows); q.to_parquet(ROOT / "data/truth_backtest.parquet")
    ll = lambda p, y: float(-np.mean(y * np.log(np.clip(p, .01, .99)) + (1 - y) * np.log(1 - np.clip(p, .01, .99))))
    md = ["# Truth Social post counts: pace model vs Kalshi", ""]
    rr, br = [], []
    for (s, hrs), z in q.groupby(["series", "hrs"]):
        rr.append(dict(series=s, hours_in=hrs, n=len(z), events=z.event.nunique(), ll_kalshi=ll((z.bid + z.ask) / 2, z.won), ll_model=ll(z.model, z.won)))
        half = z.t.median()
        for thr in (0.04, 0.08, 0.12):
            t_ = []
            for r in z.itertuples():
                for price, p, w in ((r.ask, r.model, r.won), (1 - r.bid, 1 - r.model, 1 - r.won)):
                    cst = price + fee(price)
                    if p - cst >= thr and 0.03 <= price <= 0.97:
                        t_.append(dict(event=r.event, t=r.t, cost=cst, pnl=w - cst))
            t_ = pd.DataFrame(t_)
            if len(t_) < 8:
                continue
            g = t_.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
            idx = np.random.default_rng(0).integers(0, len(g), (1000, len(g)))
            bs = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
            h1, h2 = t_[t_.t < half], t_[t_.t >= half]
            br.append(dict(series=s, hours_in=hrs, thr=thr, bets=len(t_), events=len(g), roi=t_.pnl.sum() / t_.cost.sum(),
                           lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5),
                           roi_h1=h1.pnl.sum() / h1.cost.sum() if len(h1) else np.nan, roi_h2=h2.pnl.sum() / h2.cost.sum() if len(h2) else np.nan))
    md += ["## Log-loss (lower = better)", "", pd.DataFrame(rr).round(4).to_markdown(index=False), "",
           "## Taker bets at model edge >= thr", "", pd.DataFrame(br).round(3).to_markdown(index=False), ""]
    (ROOT / "reports/truth_model.md").write_text("\n".join(md)); print("\n".join(md))


def now():
    h = hourly(); t = pd.Timestamp.now(tz=ET).floor("h")
    out = []
    for series in ("KXTRUTHSOCIAL", "KXTRUTHSOCIALD"):
        for m in get(f"{API}/markets?series_ticker={series}&status=open&limit=100").get("markets", []):
            a, b = window(m["event_ticker"], series)
            if t < a:
                continue
            known = h[(h.index >= a) & (h.index < t)].sum(); left = (b - t).total_seconds() / 3600
            R = ratio_sample(h, t, int(round(left))); samp = np.floor(known + rate_at(h, t) * left * R + 0.5)
            br = parse(m)
            if not br:
                continue
            p = bracket_p(samp, *br)
            out.append(dict(market=m["event_ticker"], bracket=m["yes_sub_title"], known=known, hours_left=round(left), fair=round(p, 3),
                            bid=float(m.get("yes_bid_dollars") or 0), ask=float(m.get("yes_ask_dollars") or 0)))
    d = pd.DataFrame(out); print(d.to_string(index=False))


if __name__ == "__main__":
    now() if len(sys.argv) > 1 and sys.argv[1] == "now" else backtest()
