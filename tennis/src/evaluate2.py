"""Does LONG-history Elo (Sackmann 2000-) add information beyond Pinnacle's opening line?

Same protocol: fit on DEV 2022-23, score HOLD 2024-26 once. Only matches where both players
have long-Elo history (>= 20 career matches each). Bets at the opening price, CLV vs the close.
Writes reports/summary_long_elo.md.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression

from backtest import ll, logit, shin
from evaluate import bets, summarize

ROOT = Path(__file__).resolve().parents[1]


def main():
    d = pd.read_parquet(ROOT / "data/with_elo.parquet").merge(pd.read_parquet(ROOT / "data/long_elo.parquet"), on="match_id")
    d["level"] = d.category.replace({"Grand Chelem": "Grand Slam", "Coupe Davis / BJK Cup": "Davis/BJK"})
    m = d[~d.walkover & d.p1_won.notna() & d.o1_open.notna() & d.o1_close.notna() & (d.year >= 2022)
          & (d.ln1 >= 20) & (d.ln2 >= 20)].copy()
    m["shin_open"] = shin(m.o1_open.values, m.o2_open.values)
    m["shin_close"] = shin(m.o1_close.values, m.o2_close.values)
    m = m[m.shin_open.notna() & m.shin_close.notna()]
    m["fair_close"] = m.shin_close
    X = lambda x: np.column_stack([logit(x.shin_open), logit(x.lelo), logit(x.elo)])
    dev, hold = m[m.year <= 2023].copy(), m[m.year >= 2024].copy()
    lr = LogisticRegression(C=1.0).fit(X(dev), dev.p1_won)
    dev["blend2"] = lr.predict_proba(X(dev))[:, 1]; hold["blend2"] = lr.predict_proba(X(hold))[:, 1]
    md = ["# Long-history Elo vs Pinnacle", "",
          f"Matches (both players ≥20 career matches in Sackmann 2000-): DEV {len(dev):,}, HOLD {len(hold):,}.",
          f"Blend coefficients [logit(open), logit(long Elo), logit(2021+ Elo)]: {np.round(lr.coef_[0], 3).tolist()}", ""]
    rows = []
    for name, x in (("DEV", dev), ("HOLD", hold)):
        for c in ["shin_open", "lelo", "elo", "blend2", "shin_close"]:
            rows.append(dict(period=name, model=c, logloss=ll(x[c], x.p1_won)))
        e = x.blend2 - x.shin_open; mv = x.shin_close - x.shin_open
        r, p = stats.pearsonr(e, mv)
        rows.append(dict(period=name, model="corr(edge vs open, move to close)", logloss=r))
    md += ["## Accuracy (log-loss; last row per period = correlation)", pd.DataFrame(rows).round(5).to_markdown(index=False), ""]
    grid = [dict(thr=t, **summarize(bets(dev, "blend2", t))) for t in (0.01, 0.02, 0.03, 0.05, 0.08)]
    g = pd.DataFrame(grid)
    md += ["## DEV betting grid (blend at opening price)", g.round(4).to_markdown(index=False), ""]
    ok = g[g.bets >= 300]
    if len(ok):
        thr = float(ok.sort_values("avg_clv", ascending=False).thr.iloc[0])
        hb = bets(hold, "blend2", thr)
        md += [f"## HOLD (scored once): EV ≥ {thr:.0%}", pd.DataFrame([summarize(hb)]).round(4).to_markdown(index=False), ""]
        lv = pd.DataFrame({k: summarize(v) for k, v in hb.groupby(["gender", "level"])}).T
        md += ["### by tour level", lv.round(4).to_markdown(), ""]
    else:
        md += ["No DEV threshold produced ≥300 bets — the blend barely departs from the opening line.", ""]
    # by level: is long Elo informative in some tiers?
    rows = []
    for (g_, lv), x in hold.groupby(["gender", "level"]):
        if len(x) < 500:
            continue
        rows.append(dict(gender=g_, level=lv, n=len(x), ll_open=ll(x.shin_open, x.p1_won), ll_blend=ll(x.blend2, x.p1_won),
                         ll_close=ll(x.shin_close, x.p1_won)))
    md += ["## HOLD log-loss by tier", pd.DataFrame(rows).round(5).to_markdown(index=False), ""]
    (ROOT / "reports/summary_long_elo.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
