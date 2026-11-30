"""Betting Elo disagreements with Pinnacle's opening line — measured against the RIGHT baseline.

A bettor with zero skill who bets at opening odds already gets negative CLV (the margin) and
worse CLV at long odds (favourite-longshot bias). So each Elo bet is compared with the average
of ALL opening-price bets in the same (odds band x tour level) cell, same period:
    excess_clv = clv - baseline_clv(cell),  excess_roi = pnl - baseline_pnl(cell).
Protocol: gap chosen on DEV 2022-23 (most excess CLV with >= 1000 bets), HOLD 2024-26 scored once.
CIs: bootstrap clustered by day. Writes reports/elo_gap.md.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from backtest import shin

ROOT = Path(__file__).resolve().parents[1]
BANDS = [1, 1.3, 1.6, 2, 2.5, 3.2, 4.5, 7, 1000]


def all_sides(m):
    a = pd.DataFrame({"day": m.date.dt.normalize(), "level": m.level, "odds": m.o1_open, "won": m.p1_won,
                      "fc": m.sc, "edge": m.lelo - m.so, "year": m.year})
    b = pd.DataFrame({"day": m.date.dt.normalize(), "level": m.level, "odds": m.o2_open, "won": 1 - m.p1_won,
                      "fc": 1 - m.sc, "edge": (1 - m.lelo) - (1 - m.so), "year": m.year})
    x = pd.concat([a, b], ignore_index=True)
    x["band"] = pd.cut(x.odds, BANDS)
    x["pnl"] = np.where(x.won == 1, x.odds - 1, -1.0)
    x["clv"] = x.fc * x.odds - 1
    base = x.groupby(["band", "level"], observed=True)[["pnl", "clv"]].transform("mean")
    x["ex_pnl"], x["ex_clv"] = x.pnl - base.pnl, x.clv - base.clv
    return x


def boot(b, col, n=1000, seed=0):
    rng = np.random.default_rng(seed)
    g = [v[col].values for _, v in b.groupby("day")]
    if not g:
        return np.nan, np.nan
    s = [np.nanmean(np.concatenate([g[i] for i in rng.integers(0, len(g), len(g))])) for _ in range(n)]
    return np.percentile(s, [2.5, 97.5])


def summ(b):
    lo, hi = boot(b, "ex_clv"); rlo, rhi = boot(b, "ex_pnl")
    return dict(bets=len(b), roi=b.pnl.mean(), clv=b.clv.mean(), excess_clv=b.ex_clv.mean(),
                excess_clv_ci=f"[{lo:+.4f}, {hi:+.4f}]", excess_roi=b.ex_pnl.mean(),
                excess_roi_ci=f"[{rlo:+.4f}, {rhi:+.4f}]")


def main():
    d = pd.read_parquet(ROOT / "data/with_elo.parquet").merge(pd.read_parquet(ROOT / "data/long_elo.parquet"), on="match_id")
    d["level"] = d.category.replace({"Grand Chelem": "Grand Slam", "Coupe Davis / BJK Cup": "Davis/BJK"})
    m = d[~d.walkover & d.p1_won.notna() & d.o1_open.notna() & d.o1_close.notna() & (d.year >= 2022)
          & (d.ln1 >= 20) & (d.ln2 >= 20)].copy()
    m["so"] = shin(m.o1_open.values, m.o2_open.values); m["sc"] = shin(m.o1_close.values, m.o2_close.values)
    m = m[m.so.notna() & m.sc.notna()]
    x = all_sides(m)
    dev, hold = x[x.year <= 2023], x[x.year >= 2024]
    g = pd.DataFrame([dict(gap=gp, **summ(dev[dev.edge >= gp])) for gp in (0.05, 0.10, 0.15, 0.20)])
    gp = float(g[g.bets >= 1000].sort_values("excess_clv", ascending=False).gap.iloc[0])
    h = summ(hold[hold.edge >= gp])
    md = ["# Long-Elo disagreement bets vs a matched zero-skill baseline", "",
          "Excess = this bet minus the average opening-price bet with the same odds band and tour level.", "",
          "## DEV 2022-23", g.round(4).to_markdown(index=False), "",
          f"## HOLD 2024-26 (scored once, gap ≥ {gp:.2f})", pd.DataFrame([h]).round(4).to_markdown(index=False), "",
          "Reading: positive excess CLV = the line moves toward Elo more than chance; excess ROI ≈ 0 = "
          "results don't follow, i.e. the close over-reacts. Raw ROI and CLV are negative because of the margin."]
    (ROOT / "reports/elo_gap.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
