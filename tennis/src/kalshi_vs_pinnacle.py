"""Backtest: buy Kalshi tennis contracts when they're cheaper than Pinnacle's fair price.

Data: Kalshi settled match markets (kalshi_hist.py) — last hourly candle at/before scheduled start —
joined to Valuebet Tennis (Pinnacle open/close odds + winner) by player full name and date (±1 day).

For the Kalshi player (YES side) we know: yes_ask (buy YES), yes_bid (=> NO costs 1 - yes_bid).
Fair probabilities: Shin-adjusted Pinnacle OPEN (known earlier — strictly no look-ahead) and
CLOSE (≈ match start, same time as the Kalshi candle; tiny timing overlap, flagged).
Fee: Kalshi taker fee ceil(0.07·P·(1-P)) per contract.
Split by time: first half of matches = DEV (choose threshold), second half = HOLD (score once).
Writes reports/kalshi_vs_pinnacle.md.
"""
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import data
from backtest import ll, shin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src"))
import probs  # noqa: E402  (Kalshi fee from the NFL project)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


def join():
    k = pd.read_parquet(ROOT / "data/kalshi_tennis.parquet")
    k["player"] = k.title.str.replace(r"\s+wins.*$", "", regex=True)
    k["pkey"] = k.player.map(norm)
    k["day"] = pd.to_datetime(k.occurrence, format="ISO8601", utc=True).dt.tz_convert(None).dt.normalize()
    k["gender"] = np.where(k.series.str.contains("WTA"), "wta", "atp")
    v = data.load()
    v = v[~v.walkover & v.p1_won.notna() & v.o1_close.notna()].copy()
    v["day"] = v.date.dt.normalize()
    v["k1"], v["k2"] = v.p1.map(norm), v.p2.map(norm)
    rows = []
    idx = {}
    for r in v.itertuples():
        for key, side in ((r.k1, 1), (r.k2, 2)):
            idx.setdefault((r.gender, key), []).append((r.day, r.Index, side))
    for r in k.itertuples():
        cands = [(abs((dd - r.day).days), i, s) for dd, i, s in idx.get((r.gender, r.pkey), [])
                 if abs((dd - r.day).days) <= 1]
        if not cands:
            continue
        _, i, s = min(cands)
        rows.append((r.Index, i, s))
    j = pd.DataFrame(rows, columns=["ki", "vi", "side"])
    out = k.loc[j.ki].reset_index(drop=True).join(
        v.loc[j.vi, ["match_id", "category", "surface", "o1_open", "o2_open", "o1_close", "o2_close",
                     "p1_won", "date"]].reset_index(drop=True))
    out["side"] = j.side.values
    s = out.side == 1
    out["odds_open"] = np.where(s, out.o1_open, out.o2_open); out["odds_open_opp"] = np.where(s, out.o2_open, out.o1_open)
    out["odds_close"] = np.where(s, out.o1_close, out.o2_close); out["odds_close_opp"] = np.where(s, out.o2_close, out.o1_close)
    out["won"] = np.where(s, out.p1_won, 1 - out.p1_won)
    out["fair_open"] = shin(out.odds_open.values, out.odds_open_opp.values)
    out["fair_close"] = shin(out.odds_close.values, out.odds_close_opp.values)
    # sanity: Kalshi result should agree with Valuebet winner
    out["agree"] = (out.result == "yes") == (out.won == 1)
    return out


def trades(x, fair_col, thr):
    """Buy YES if fair - (ask+fee) >= thr; buy NO if (1-fair) - (no_ask+fee) >= thr."""
    rows = []
    for r in x.itertuples():
        f = getattr(r, fair_col)
        if not np.isfinite(f):
            continue
        for side, price, p, win in (("YES", r.yes_ask, f, r.won == 1), ("NO", 1 - r.yes_bid, 1 - f, r.won == 0)):
            if not 0.02 <= price <= 0.98:
                continue
            cost = price + float(probs.kalshi_fee(price))
            if p - cost >= thr:
                rows.append(dict(date=r.date, series=r.series, side=side, price=price, cost=cost, fair=p,
                                 edge=p - cost, won=win, pnl=(1 - cost) if win else -cost))
    return pd.DataFrame(rows)


def summ(t):
    if t.empty:
        return dict(bets=0)
    roi = t.pnl.sum() / t.cost.sum()
    r = t.pnl / t.cost
    return dict(bets=len(t), win_pct=t.won.mean(), avg_price=t.price.mean(), avg_edge=t.edge.mean(),
                roi=roi, roi_ci95=1.96 * r.std(ddof=1) / np.sqrt(len(t)),
                p=stats.ttest_1samp(r, 0).pvalue / 2 if roi > 0 else 1.0)


def main():
    x = join()
    md = ["# Kalshi tennis vs Pinnacle — backtest", "",
          f"Kalshi settled match markets with a pre-start price, joined to Pinnacle: {len(x):,} player-markets "
          f"({x.event.nunique():,} matches), {x.date.min().date()} → {x.date.max().date()}. "
          f"Kalshi result agrees with Valuebet winner in {x.agree.mean():.1%} (disagreements dropped).", ""]
    x = x[x.agree].sort_values("date").reset_index(drop=True)
    n_all = len(x)
    # Only REAL, tradeable quotes: a two-sided book with spread <= 5c. Empty books show ask 0.99 / bid 0
    # (nobody quoting) and produced fake 20%+ "edges" in the first run.
    x = x[(x.yes_bid > 0.01) & (x.yes_ask < 0.99) & ((x.yes_ask - x.yes_bid) <= 0.05)].reset_index(drop=True)
    md += [f"Tradeable pre-match quotes (bid>1c, ask<99c, spread<=5c): {len(x):,} of {n_all:,}.", ""]
    x["mid"] = (x.yes_ask + x.yes_bid) / 2
    y = x.won
    acc = pd.DataFrame([dict(source=c, logloss=ll(x[c].clip(0.01, 0.99), y), brier=float(np.mean((x[c] - y) ** 2)))
                        for c in ["mid", "fair_open", "fair_close"]])
    md += ["## Who's more accurate before the match?", acc.round(5).to_markdown(index=False), ""]
    x["gap_vs_close"] = x.mid - x.fair_close
    md += [f"Average |Kalshi mid − Pinnacle fair close| = {x.gap_vs_close.abs().mean():.3f}; spread (ask−bid) "
           f"averages {(x.yes_ask - x.yes_bid).mean():.3f}.", ""]

    # Kalshi favourite-longshot bias: buy YES at ask in each price band
    x["band"] = pd.cut(x.yes_ask, [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1])
    fl = x.groupby("band", observed=True).apply(lambda z: pd.Series({
        "n": len(z), "ask": z.yes_ask.mean(), "won": z.won.mean(),
        "roi_buy_yes": ((z.won - z.yes_ask - z.yes_ask.map(probs.kalshi_fee)) / (z.yes_ask + z.yes_ask.map(probs.kalshi_fee))).mean()}),
        include_groups=False)
    md += ["## Kalshi favourite-longshot check (buy YES at the pre-match ask, after fee)", fl.round(4).to_markdown(), ""]

    half = x.date.quantile(0.5)
    dev, hold = x[x.date <= half], x[x.date > half]
    md += [f"DEV = matches ≤ {half.date()} ({len(dev):,}), HOLD = after ({len(hold):,}).", ""]
    for fair in ("fair_open", "fair_close"):
        g = pd.DataFrame([dict(fair=fair, thr=t, **summ(trades(dev, fair, t))) for t in (0.0, 0.02, 0.04, 0.06, 0.08)])
        md += [f"## DEV: buy when Kalshi is cheaper than Pinnacle `{fair}` by ≥ thr (after fee)", g.round(4).to_markdown(index=False), ""]
        ok = g[g.bets >= 100]
        if len(ok):
            thr = float(ok.sort_values("roi", ascending=False).thr.iloc[0])
            ht = trades(hold, fair, thr)
            md += [f"### HOLD (scored once) with thr {thr:.0%}", pd.DataFrame([summ(ht)]).round(4).to_markdown(index=False), ""]
            if len(ht):
                bys = pd.DataFrame({k: summ(v) for k, v in ht.groupby("series")}).T
                md += [bys.round(4).to_markdown(), ""]
    (ROOT / "reports/kalshi_vs_pinnacle.md").write_text("\n".join(md))
    x.drop(columns=["band"], errors="ignore").to_parquet(ROOT / "data/kalshi_joined.parquet")
    print("\n".join(md))


if __name__ == "__main__":
    main()
