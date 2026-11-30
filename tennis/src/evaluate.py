"""DEV (2022-23) choose -> HOLD (2024-26) score once. Writes reports/summary.md.

Bets at the OPENING price. CLV% for a bet = (closing fair prob of that side) x (opening odds) - 1,
i.e. the expected return if the closing line is the truth. Positive average CLV = beating the close,
the best early evidence of a real edge.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression

from backtest import ll, logit, shin

ROOT = Path(__file__).resolve().parents[1]
THRESHOLDS = [0.02, 0.04, 0.06, 0.08, 0.12]


def bets(x, pcol, thr):
    """Bet the side with EV >= thr at the opening price. Returns per-bet frame."""
    p1 = x[pcol].values
    ev1 = p1 * x.o1_open.values - 1
    ev2 = (1 - p1) * x.o2_open.values - 1
    side1 = (ev1 >= thr) & (ev1 >= ev2)
    side2 = (ev2 >= thr) & ~side1
    out = []
    for mask, odds, won, fair_close in ((side1, x.o1_open, x.p1_won, x.fair_close),
                                       (side2, x.o2_open, 1 - x.p1_won, 1 - x.fair_close)):
        sel = x[mask]
        o, w, fc = odds[mask].values, won[mask].values, fair_close[mask].values
        out.append(pd.DataFrame({"date": sel.date.values, "level": sel.level.values, "gender": sel.gender.values,
                                 "odds": o, "won": w, "pnl": np.where(w == 1, o - 1, -1.0),
                                 "clv": fc * o - 1}))
    return pd.concat(out, ignore_index=True)


def summarize(b):
    if len(b) == 0:
        return dict(bets=0)
    se = b.pnl.std(ddof=1) / np.sqrt(len(b))
    return dict(bets=len(b), win_pct=b.won.mean(), avg_odds=b.odds.mean(), roi=b.pnl.mean(),
                roi_ci95=1.96 * se, p_roi=stats.ttest_1samp(b.pnl, 0).pvalue / 2 if b.pnl.mean() > 0 else 1.0,
                avg_clv=b.clv.mean(), clv_pos=(b.clv > 0).mean(),
                p_clv=stats.ttest_1samp(b.clv, 0).pvalue / 2 if b.clv.mean() > 0 else 1.0)


def main():
    d = pd.read_parquet(ROOT / "data/with_elo.parquet")
    d["level"] = d.category.replace({"Grand Chelem": "Grand Slam", "Coupe Davis / BJK Cup": "Davis/BJK"})
    m = d[~d.walkover & d.p1_won.notna() & d.o1_open.notna() & d.o1_close.notna() & (d.year >= 2022)].copy()
    m["shin_open"] = shin(m.o1_open.values, m.o2_open.values)
    m["shin_close"] = shin(m.o1_close.values, m.o2_close.values)
    m["fair_close"] = m.shin_close
    dev, hold = m[m.year <= 2023], m[m.year >= 2024]

    feats = lambda x: np.column_stack([logit(x.shin_open), logit(x.elo),
                                       logit(x.elo) * np.log1p(x.exp_n)])
    lr = LogisticRegression(C=1.0).fit(feats(dev), dev.p1_won)
    for x in (dev, hold, m):
        x["blend"] = lr.predict_proba(feats(x))[:, 1]
    # NOTE: dev/hold are copies; recompute on each
    dev = m[m.year <= 2023].copy(); hold = m[m.year >= 2024].copy()
    dev["blend"] = lr.predict_proba(feats(dev))[:, 1]; hold["blend"] = lr.predict_proba(feats(hold))[:, 1]

    md = ["# Tennis model — backtest summary", "",
          f"Matches with opening+closing Pinnacle odds: DEV 2022-23 = {len(dev):,}, HOLD 2024-26 = {len(hold):,}.",
          f"Elo: k0={d.attrs.get('k0', 250)}, surface weight 0.3 (tuned on DEV log-loss). "
          f"Blend coefficients [logit(open), logit(elo), logit(elo)*log(1+exp)]: {np.round(lr.coef_[0], 3).tolist()}", ""]

    rows = []
    for name, x in (("DEV", dev), ("HOLD", hold)):
        for c in ["mkt_open", "shin_open", "elo", "blend", "mkt_close", "shin_close"]:
            rows.append(dict(period=name, model=c, logloss=ll(x[c], x.p1_won),
                             brier=float(np.mean((x[c] - x.p1_won) ** 2))))
    md += ["## Accuracy (lower is better)", pd.DataFrame(rows).round(5).to_markdown(index=False), ""]

    # does blend edge vs the opening line predict the move to the close?
    for name, x in (("DEV", dev), ("HOLD", hold)):
        edge = x.blend - x.shin_open; move = x.shin_close - x.shin_open
        r, p = stats.pearsonr(edge, move)
        md.append(f"- {name}: corr(blend − open, close − open) = {r:+.3f} (p={p:.2g}); "
                  f"slope {np.polyfit(edge, move, 1)[0]:+.3f}")
    md.append("")

    grid = []
    for thr in THRESHOLDS:
        for model in ("blend", "elo"):
            grid.append(dict(model=model, thr=thr, **summarize(bets(dev, model, thr))))
    g = pd.DataFrame(grid)
    md += ["## DEV betting grid (bets at opening price)", g.round(4).to_markdown(index=False), ""]
    # selection rule fixed in advance: blend model, threshold with best DEV avg CLV among >=1000 bets
    cand = g[(g.model == "blend") & (g.bets >= 1000)]
    if cand.empty:   # audit: the blend ~equals the opening line, so it almost never bets
        md += ["**No blend threshold produced ≥1000 DEV bets: the blend barely departs from the opening "
               "line, so there is nothing to bet. See elo_gap.md for the raw-Elo disagreement test.**"]
        (ROOT / "reports/summary.md").write_text("\n".join(md)); print("\n".join(md)); return
    thr = float(cand.sort_values("avg_clv", ascending=False).thr.iloc[0])
    hb = bets(hold, "blend", thr)
    hb.to_csv(ROOT / "reports/holdout_bets.csv", index=False)
    md += [f"## HOLDOUT (scored once): blend, EV ≥ {thr:.0%} at opening price",
           pd.DataFrame([summarize(hb)]).round(4).to_markdown(index=False), ""]
    lv = pd.DataFrame({k: summarize(v) for k, v in hb.groupby(["gender", "level"])}).T
    md += ["### HOLD by tour level", lv.round(4).to_markdown(), ""]
    yr = pd.DataFrame({k: summarize(v) for k, v in hb.groupby(hb.date.dt.year)}).T
    md += ["### HOLD by year", yr.round(4).to_markdown(), ""]
    (ROOT / "reports/summary.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
