"""Exploratory analysis of the tennis betting market (thread step 3). Writes reports/eda.md."""
from pathlib import Path

import numpy as np
import pandas as pd

import data

ROOT = Path(__file__).resolve().parents[1]


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))


def main():
    d = data.load()
    d = d[~d.walkover & d.o1_open.notna() & d.o1_close.notna() & d.p1_won.notna()].copy()
    d["level"] = d.category.replace({"Grand Chelem": "Grand Slam", "Coupe Davis / BJK Cup": "Davis/BJK"})
    y = d.p1_won
    md = ["# Tennis market: exploratory analysis", "",
          f"{len(d):,} completed matches 2021-2026 with Pinnacle opening AND closing odds "
          "(no-vig, proportional method). p1/p2 order is the data source's, not winner-first.", ""]

    rows = []
    for (g, lv), x in d.groupby(["gender", "level"]):
        rows.append(dict(gender=g, level=lv, matches=len(x), margin_open=x.margin_open.mean(),
                         margin_close=x.margin_close.mean(),
                         logloss_open=ll(x.mkt_open, x.p1_won), logloss_close=ll(x.mkt_close, x.p1_won),
                         mean_abs_move=(x.mkt_close - x.mkt_open).abs().mean(),
                         close_better=ll(x.mkt_open, x.p1_won) - ll(x.mkt_close, x.p1_won)))
    t = pd.DataFrame(rows).sort_values(["gender", "matches"], ascending=[True, False])
    md += ["## Market accuracy by tour level", "Lower log-loss = more accurate. `close_better` > 0 means the "
           "closing line beats the opening line (information arrives between open and close).",
           t.round(4).to_markdown(index=False), ""]

    # favourite-longshot bias at the close: ROI of betting each side at closing odds, by price band
    long = pd.concat([
        pd.DataFrame({"p": d.mkt_close, "odds": d.o1_close, "won": d.p1_won, "level": d.level}),
        pd.DataFrame({"p": 1 - d.mkt_close, "odds": d.o2_close, "won": 1 - d.p1_won, "level": d.level})])
    long["band"] = pd.cut(long.p, [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1])
    fl = long.groupby("band", observed=True).agg(bets=("won", "size"), implied=("p", "mean"),
                                                 actual=("won", "mean"),
                                                 roi_at_close=("won", lambda w: 0))
    fl["roi_at_close"] = long.groupby("band", observed=True).apply(
        lambda x: (x.won * x.odds).mean() - 1, include_groups=False)
    md += ["## Favourite-longshot bias (closing odds, all levels)",
           "If longshots are overbet, `actual` < `implied` for low bands and ROI is worse there.",
           fl.round(4).to_markdown(), ""]
    for lv in ["Main tour", "Challenger", "ITF"]:
        x = long[long.level == lv]
        r = x.groupby("band", observed=True).apply(lambda z: pd.Series(
            {"bets": len(z), "implied": z.p.mean(), "actual": z.won.mean(), "roi": (z.won * z.odds).mean() - 1}),
            include_groups=False)
        md += [f"**{lv}**", r.round(4).to_markdown(), ""]

    # line movement: does the side the line moves toward win more than the close implies?
    d["move"] = d.mkt_close - d.mkt_open
    m = d[d.move.abs() >= 0.03]
    side_p = np.where(m.move > 0, m.mkt_close, 1 - m.mkt_close)
    side_w = np.where(m.move > 0, m.p1_won, 1 - m.p1_won)
    md += ["## Steam: matches where the line moved ≥3 pts", f"{len(m):,} matches. The side the market moved "
           f"TOWARD won {side_w.mean():.3f} vs closing-implied {side_p.mean():.3f} — the close already captures "
           "the move." if abs(side_w.mean() - side_p.mean()) < 0.01 else
           f"{len(m):,} matches. The side the market moved toward won {side_w.mean():.3f} vs closing-implied "
           f"{side_p.mean():.3f}.", ""]
    (ROOT / "reports/eda.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
