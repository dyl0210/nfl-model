"""EDA on Kalshi basketball markets with leak-safe pre-game quotes (eda/data/<series>.parquet).

For each series:
  - calibration: pre-game mid vs actual hit rate, by price band
  - taker ROI: buy YES at the ask / buy NO at (1 - bid), Kalshi taker fee included, by price band
  - YES-side meaning: player props YES = over the line; totals/team totals YES = over; spreads YES = the named
    team (usually the favourite) covers a positive margin
  - props: by ladder rung (lowest line offered for that player-game = rung 1)
  - stability: first vs second half of the sample (by date); 95% CI by bootstrapping whole GAMES
Quotes used: both sides present, 0 < bid, ask < 1, ask - bid <= 0.10 (tight = <= 0.04 shown separately).
Writes eda/reports/eda_basketball.md
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src"))
import probs  # noqa: E402

BANDS = [0, .1, .2, .35, .5, .65, .8, .9, 1]
fee = np.vectorize(lambda p: float(probs.kalshi_fee(p)), otypes=[float])


def load(series):
    d = pd.read_parquet(ROOT / f"data/{series}.parquet")
    d = d[d.result.isin(["yes", "no"]) & (d.bid > 0) & (d.ask < 1) & (d.ask > d.bid) & (d.ask - d.bid <= 0.10)].copy()
    d["won"] = (d.result == "yes").astype(float)
    d["mid"] = (d.bid + d.ask) / 2
    d["date"] = pd.to_datetime(d.cutoff, unit="s", utc=True)
    return d


def boot(t, n=1000, seed=0):
    rng = np.random.default_rng(seed)
    g = t.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
    if len(g) < 5:
        return (np.nan, np.nan)
    idx = rng.integers(0, len(g), (n, len(g)))
    r = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
    return tuple(np.percentile(r, [2.5, 97.5]))


def side(d, s):
    t = d.copy()
    if s == "YES":
        t["price"] = t.ask; t["w"] = t.won
    else:
        t["price"] = 1 - t.bid; t["w"] = 1 - t.won
    t["cost"] = t.price + fee(t.price)
    t["pnl"] = t.w - t.cost
    return t


def summary(t):
    if len(t) == 0:
        return dict(n=0)
    lo, hi = boot(t)
    half = t.date.median()
    a, b = t[t.date < half], t[t.date >= half]
    return dict(n=len(t), games=t.event.nunique(), avg_price=t.price.mean(), win=t.w.mean(),
                roi=t.pnl.sum() / t.cost.sum(), ci95=f"[{lo:+.3f}, {hi:+.3f}]",
                roi_1st_half=a.pnl.sum() / a.cost.sum() if len(a) else np.nan,
                roi_2nd_half=b.pnl.sum() / b.cost.sum() if len(b) else np.nan)


def rungs(d):
    d = d.copy()
    d["player"] = d["sub"].str.split(":").str[0]
    d["line"] = pd.to_numeric(d["sub"].str.extract(r"(\d+)\+")[0], errors="coerce")
    d["rung"] = d.groupby(["event", "player"]).line.rank(method="dense")
    d["n_rungs"] = d.groupby(["event", "player"]).line.transform("nunique")
    return d


def analyze(series):
    d = load(series)
    if d.empty:
        return [f"## {series}: no usable quotes", ""]
    md = [f"## {series}", f"{len(d):,} markets with a pre-game quote (spread <= 10c), {d.event.nunique():,} games, "
          f"{d.date.min():%b %d} - {d.date.max():%b %d}. Overall YES hit rate {d.won.mean():.1%} vs avg mid {d.mid.mean():.1%}.", ""]
    d["band"] = pd.cut(d.mid, BANDS)
    cal = d.groupby("band", observed=True).agg(n=("won", "size"), avg_mid=("mid", "mean"), hit=("won", "mean"))
    cal["hit_minus_mid"] = cal.hit - cal.avg_mid
    md += ["Calibration (pre-game mid vs result):", cal.round(3).to_markdown(), ""]
    rows = []
    for s in ("YES", "NO"):
        t = side(d, s)
        rows.append(dict(side=s, band="ALL", **summary(t)))
        rows.append(dict(side=s, band="tight<=4c", **summary(t[d.ask - d.bid <= 0.04])))
        for lo, hi in zip(BANDS[:-1], BANDS[1:]):
            x = t[(t.price > lo) & (t.price <= hi)]
            if len(x) >= 30:
                rows.append(dict(side=s, band=f"{lo:.2f}-{hi:.2f}", **summary(x)))
    md += ["Taker ROI (buy at the ask, fee included):", pd.DataFrame(rows).round(3).to_markdown(index=False), ""]
    if d["sub"].str.contains(r":\s*\d+\+", regex=True).mean() > 0.5:
        r = rungs(d)
        rr = []
        for k in (1, 2, 3, 4, 5):
            for s in ("YES", "NO"):
                x = side(r[r.rung == k], s)
                if len(x) >= 50:
                    rr.append(dict(rung=k, side=s, **summary(x)))
        top = r[r.rung == r.n_rungs]
        for s in ("YES", "NO"):
            rr.append(dict(rung="highest", side=s, **summary(side(top, s))))
        md += ["By ladder rung (1 = lowest line offered for that player):", pd.DataFrame(rr).round(3).to_markdown(index=False), ""]
    return md


def main(series_list):
    md = ["# Kalshi basketball markets — EDA (pre-game quotes, leak-safe)", ""]
    for s in series_list:
        if (ROOT / f"data/{s}.parquet").exists():
            md += analyze(s)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/eda_basketball.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main(sys.argv[1:])
