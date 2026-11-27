"""Run the full pre-registered protocol: DEV selection -> one HOLDOUT evaluation.

Usage: python3 src/run.py   (writes reports/*.csv and reports/summary.md)
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import backtest as bt

ROOT = Path(__file__).resolve().parents[1]
REP = ROOT / "reports"
REP.mkdir(exist_ok=True)


def calibration_table(te, col, sigma=13.5):
    p = stats.norm.cdf(te[col] / sigma)
    y = (te.result > 0).astype(float)
    bins = pd.cut(p, [0, .2, .35, .5, .65, .8, 1])
    return pd.DataFrame({"pred": p, "actual": y}).groupby(bins, observed=True).agg(
        n=("actual", "size"), pred=("pred", "mean"), actual=("actual", "mean")).round(3)


def bias_table(te, col):
    """Systematic error of predicted margin across game environments."""
    e = te.result - te[col]
    groups = {
        "all": slice(None), "div": te["div"] == 1, "non_div": te["div"] == 0,
        "dome": te.dome == 1, "wind>=15": te.wind >= 15,
        "home_fav>=7": te.spread_line >= 7, "home_dog>=7": te.spread_line <= -7,
        "early(wk<=4)": te.week <= 4, "late(wk>=13)": te.week >= 13,
        "qb_change_any": (te.h_qb_change + te.a_qb_change) > 0,
        "playoffs": te.game_type != "REG",
    }
    return pd.DataFrame([dict(segment=k, n=int(np.sum(np.ones(len(te))[v] if isinstance(v, slice) else v)),
                              mean_err=e[v].mean(), mae=e[v].abs().mean()) for k, v in groups.items()]).round(3)


def main():
    df = pd.read_parquet(ROOT / "data/features.parquet")
    side_cols = [f"pred_{m}_{k}" for m in bt.SIDE_FEATS for k in ("raw", "resid")]
    tot_cols = ["pred_tot_raw", "pred_tot_resid"]

    # ---------------- DEV ----------------
    dev_s = bt.walk_forward(df, bt.DEV, "spread_line", "result", bt.SIDE_FEATS)
    dev_t = bt.walk_forward(df, bt.DEV, "total_line", "total", {"tot": bt.TOT_FEATS})
    acc_s = bt.accuracy(dev_s, side_cols, "result", "spread_line")
    acc_t = bt.accuracy(dev_t, tot_cols, "total", "total_line")

    grid = []
    for c in side_cols:
        for thr in bt.THRESHOLDS:
            grid.append(dict(market="side", model=c, thr=thr, **bt.summarize(bt.grade_sides(dev_s, c, thr))))
    for c in tot_cols:
        for thr in bt.THRESHOLDS:
            grid.append(dict(market="total", model=c, thr=thr, **bt.summarize(bt.grade_totals(dev_t, c, thr))))
    grid = pd.DataFrame(grid)
    n_configs = len(grid)
    grid["p_bonferroni"] = (grid.p_vs_breakeven * n_configs).clip(upper=1)
    grid.round(4).to_csv(REP / "dev_grid.csv", index=False)

    # Selection rule (fixed in advance): model with lowest DEV RMSE among non-market
    # models; threshold = the one with best DEV ROI among those with >= 300 bets.
    def choose(acc, market_name):
        best_model = acc[acc.model != acc.model.iloc[0]].sort_values("rmse").model.iloc[0]
        g = grid[(grid.model == best_model) & (grid.bets >= 300)]
        thr = float(g.sort_values("roi", ascending=False).thr.iloc[0])
        return best_model, thr

    side_model, side_thr = choose(acc_s, "side")
    tot_model, tot_thr = choose(acc_t, "total")

    # ---------------- HOLDOUT (scored once) ----------------
    hold_s = bt.walk_forward(df, bt.HOLD, "spread_line", "result", bt.SIDE_FEATS)
    hold_t = bt.walk_forward(df, bt.HOLD, "total_line", "total", {"tot": bt.TOT_FEATS})
    hs_bets = bt.grade_sides(hold_s, side_model, side_thr)
    ht_bets = bt.grade_totals(hold_t, tot_model, tot_thr)
    hs_bets.to_csv(REP / "holdout_side_bets.csv", index=False)
    ht_bets.to_csv(REP / "holdout_total_bets.csv", index=False)
    res = dict(
        n_configs_tried=n_configs,
        side=dict(model=side_model, thr=side_thr, **bt.summarize(hs_bets)),
        total=dict(model=tot_model, thr=tot_thr, **bt.summarize(ht_bets)),
        side_by_season={int(s): {k: round(float(v), 3) for k, v in bt.summarize(b).items()} for s, b in hs_bets.groupby("season")},
    )

    acc_hold_s = bt.accuracy(hold_s, side_cols, "result", "spread_line")
    acc_hold_t = bt.accuracy(hold_t, tot_cols, "total", "total_line")
    brier_dev = bt.win_prob_brier(dev_s, side_cols)
    brier_hold = bt.win_prob_brier(hold_s, side_cols)
    calib = calibration_table(hold_s, side_model)
    bias = bias_table(hold_s, side_model)

    with open(REP / "results.json", "w") as f:
        json.dump(res, f, indent=1, default=float)
    hold_s.to_parquet(REP / "holdout_side_preds.parquet")

    md = ["# Backtest summary", "",
          f"Configurations tried on DEV: **{n_configs}** (Bonferroni applied in dev_grid.csv)", "",
          "## DEV accuracy — margin (lower is better)", acc_s.round(3).to_markdown(index=False), "",
          "## DEV accuracy — totals", acc_t.round(3).to_markdown(index=False), "",
          "## DEV best 10 configs by ROI (beware: selection bias)",
          grid.sort_values("roi", ascending=False).head(10).round(4).to_markdown(index=False), "",
          f"## Chosen: sides `{side_model}` thr {side_thr}; totals `{tot_model}` thr {tot_thr}", "",
          "## HOLDOUT accuracy — margin", acc_hold_s.round(3).to_markdown(index=False), "",
          "## HOLDOUT accuracy — totals", acc_hold_t.round(3).to_markdown(index=False), "",
          "## HOLDOUT betting results", pd.DataFrame([res["side"] | {"market": "side"},
                                                    res["total"] | {"market": "total"}]).round(4).to_markdown(index=False), "",
          "## HOLDOUT sides by season", pd.DataFrame(res["side_by_season"]).T.to_markdown(), "",
          "## Win-prob Brier (DEV)", brier_dev.round(4).to_markdown(index=False), "",
          "## Win-prob Brier (HOLDOUT)", brier_hold.round(4).to_markdown(index=False), "",
          f"## Calibration (HOLDOUT, {side_model})", calib.to_markdown(), "",
          f"## Systematic bias by segment (HOLDOUT, {side_model}; mean_err = actual - pred)",
          bias.to_markdown(index=False)]
    (REP / "summary.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
