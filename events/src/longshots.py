"""Long-shot backtest on Kalshi sports event markets (next team, coach, awards, draft, trades, retire).

At horizon H days before each market closed, take the last daily candle: YES bid/ask.
Strategies (Kalshi taker fee included, ceil(0.07 P(1-P)) per contract):
  SELL longshots: buy NO at (1 - yes_bid) on every outcome with yes_ask <= X
  BUY  longshots: buy YES at yes_ask on the same outcomes (comparison)
ROI = profit / cost. 95% CI by bootstrapping EVENTS (outcomes in one event are not independent).
Also: event overround = sum of YES mids across an event's outcomes at the horizon.
Writes reports/longshots.md.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src"))
import probs  # noqa: E402

HORIZONS = [30, 14, 7, 3, 1]
CAPS = [0.03, 0.05, 0.10, 0.15, 0.20]


def snapshots():
    m = pd.read_parquet(ROOT / "data/markets.parquet")
    d = pd.read_parquet(ROOT / "data/daily.parquet")
    m["close_ts"] = pd.to_datetime(m.close_time, format="ISO8601", utc=True).map(lambda t: int(t.timestamp()))
    d = d.merge(m[["ticker", "close_ts"]], on="ticker")
    out = []
    for h in HORIZONS:
        x = d[d.day_end <= d.close_ts - h * 86400].sort_values("day_end").groupby("ticker").tail(1)
        x = x[x.yes_ask.notna() & x.yes_bid.notna() & (x.yes_bid > 0) & (x.yes_ask < 1)]
        out.append(x.assign(h=h))
    s = pd.concat(out).merge(m[["ticker", "series", "family", "event", "result", "volume"]], on="ticker")
    s["won"] = (s.result == "yes").astype(float)
    return s


def boot_roi(t, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    ev = t.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
    if len(ev) < 2:
        return np.nan, np.nan
    idx = rng.integers(0, len(ev), (n, len(ev)))
    roi = ev.p.values[idx].sum(1) / ev.c.values[idx].sum(1)
    return np.percentile(roi, [2.5, 97.5])


def strat(s, cap, side):
    t = s[s.yes_ask <= cap].copy()
    if side == "NO":
        t["price"] = 1 - t.yes_bid; t["w"] = 1 - t.won
    else:
        t["price"] = t.yes_ask; t["w"] = t.won
    t = t[(t.price > 0.01) & (t.price < 0.995)]
    t["cost"] = t.price + t.price.map(lambda p: float(probs.kalshi_fee(p)))
    t["pnl"] = t.w - t.cost
    return t


def main():
    s = snapshots()
    md = ["# Kalshi sports event markets — long-shot backtest", "",
          f"{s.ticker.nunique():,} outcomes, {s.event.nunique():,} events, {s.family.value_counts().to_dict()} "
          f"(settled {pd.read_parquet(ROOT / 'data/markets.parquet').close_time.min()[:10]} → now; Kalshi keeps ~2 months).", ""]
    s["mid"] = (s.yes_ask + s.yes_bid) / 2
    ov = s.groupby(["h", "event"]).mid.sum().groupby("h").median()
    md += ["## Event overround (median sum of YES mids per event)", ov.round(3).to_frame("sum_yes").to_markdown(), ""]
    # calibration of long shots
    cal = s[s.yes_ask <= 0.20].assign(band=lambda z: pd.cut(z.yes_ask, [0, .03, .05, .1, .15, .2])).groupby(["h", "band"], observed=True).agg(
        n=("won", "size"), events=("event", "nunique"), avg_ask=("yes_ask", "mean"), hit_rate=("won", "mean"))
    md += ["## How often long shots actually hit", cal.round(4).to_markdown(), ""]
    for side in ("NO", "YES"):
        rows = []
        for h in HORIZONS:
            for cap in CAPS:
                t = strat(s[s.h == h], cap, side)
                if t.empty:
                    continue
                lo, hi = boot_roi(t)
                rows.append(dict(days_before=h, yes_price_max=cap, bets=len(t), events=t.event.nunique(),
                                 avg_cost=t.cost.mean(), win_rate=t.w.mean(), roi=t.pnl.sum() / t.cost.sum(),
                                 roi_ci95=f"[{lo:+.3f}, {hi:+.3f}]", profit_per_100_bets=100 * t.pnl.mean()))
        md += [f"## {'SELL' if side == 'NO' else 'BUY'} long shots ({side} side)", pd.DataFrame(rows).round(4).to_markdown(index=False), ""]
    # by family at 7 days, cap 10c, NO side
    t = strat(s[s.h == 7], 0.10, "NO")
    fam = t.groupby("family").apply(lambda z: pd.Series({"bets": len(z), "events": z.event.nunique(), "win_rate": z.w.mean(),
                                                         "roi": z.pnl.sum() / z.cost.sum(), "worst_event_loss": z.groupby("event").pnl.sum().min()}),
                                    include_groups=False)
    md += ["## SELL long shots ≤10¢, 7 days before, by family", fam.round(4).to_markdown(), ""]
    (ROOT / "reports/longshots.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
