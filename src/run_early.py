"""Betting EARLY (Tuesday) lines: does the model beat the close? (2020-2026)

For each test season S (walk-forward), models are trained on seasons < S using the
closing line as the market input (that's the relationship being learned), then applied
to season S with the TUESDAY line substituted as the market input — exactly what we'd
know when betting Tuesday. Features are pre-game (no injury report yet on Tuesday,
so injury features are not used).

Questions:
  Q1 CLV: does edge = model − Tuesday line predict line movement (close − Tuesday)?
  Q2 Bets at the best Tuesday number: win rate/ROI vs results, and average CLV.
All configs reported; Holm correction across them. Writes reports/early_lines.md.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import backtest as bt

ROOT = Path(__file__).resolve().parents[1]
CTX = ["neutral", "div", "rest_diff"]
SIDE = {"elo": ["elo_diff"] + CTX,
        "epa_elo": ["elo_diff", "diff_epa", "diff_epa_n", "diff_sr", "diff_pass_epa", "diff_rush_epa"] + CTX}
TOT = {"tot": ["sum_epa", "sum_epa_n", "sum_sr", "sum_pass_epa", "sum_rush_epa", "dome", "div"]}
SEASONS = range(2020, 2027)
THR = [1.0, 2.0, 3.0]


def predict(df, target, close_col, early_col, feats_map):
    out = []
    for s in SEASONS:
        tr = df[(df.season < s) & df[target].notna() & df[close_col].notna()]
        te = df[(df.season == s) & df[target].notna() & df[early_col].notna()].copy()
        if te.empty:
            continue
        te_in = te.copy()
        te_in[close_col] = te_in[early_col]        # model only sees the Tuesday line
        for name, f in feats_map.items():
            for k in ("raw", "resid"):
                te[f"pred_{name}_{k}"] = bt.fit_predict(tr, te_in, f, target, k, close_col)
        out.append(te)
    return pd.concat(out, ignore_index=True)


def bets(te, col, thr, kind):
    if kind == "side":
        edge = te[col] - te.early_spread
        t = te[edge.abs() >= thr].copy(); e = edge[edge.abs() >= thr]
        home = e > 0
        line = np.where(home, t.best_home_line, t.best_away_line)
        mm = np.where(home, t.result - line, line - t.result)
        clv = np.where(home, t.spread_line - line, line - t.spread_line)   # + = got a better number than close
    else:
        edge = te[col] - te.early_total
        t = te[edge.abs() >= thr].copy(); e = edge[edge.abs() >= thr]
        over = e > 0
        line = np.where(over, t.best_over_line, t.best_under_line)
        mm = np.where(over, t.total - line, line - t.total)
        clv = np.where(over, t.total_line - line, line - t.total_line)
    pnl = np.where(mm == 0, 0.0, np.where(mm > 0, 100 / 110, -1.0))       # -110 assumed
    return pd.DataFrame({"season": t.season, "week": t.week, "pnl": pnl, "clv": clv,
                         "win": mm > 0, "push": mm == 0})


def holm(p):
    p = np.asarray(p); o = np.argsort(p); out = np.empty(len(p)); run = 0
    for r, i in enumerate(o):
        run = max(run, min(1, (len(p) - r) * p[i])); out[i] = run
    return out


def main():
    df = pd.read_parquet(ROOT / "data/features.parquet")
    el = pd.read_csv(ROOT / "data/early_lines.csv")
    df = df.merge(el, on="game_id", how="left")   # keep pre-2020 games for training
    df = df[df.game_type == "REG"]
    s = predict(df, "result", "spread_line", "early_spread", SIDE)
    t = predict(df, "total", "total_line", "early_total", TOT)
    s["move"] = s.spread_line - s.early_spread
    t["move"] = t.total_line - t.early_total

    md = ["# Early-week (Tuesday) lines, 2020-2026", "",
          f"{len(s)} completed regular-season games with a Tuesday snapshot (median of US books). "
          "Bets are taken at the **best** Tuesday number across books, graded at −110. CLV = points "
          "better than the closing consensus line (nflverse). Walk-forward: each season's model "
          "trained only on earlier seasons.", ""]

    md += ["## How much do lines move Tuesday → close?", pd.DataFrame({
        "market": ["spread", "total"],
        "mean_abs_move": [s.move.abs().mean(), t.move.abs().mean()],
        "share_moved": [(s.move != 0).mean(), (t.move != 0).mean()],
        "share_moved_1+": [(s.move.abs() >= 1).mean(), (t.move.abs() >= 1).mean()],
        "close_more_accurate": [((s.result - s.spread_line).abs() < (s.result - s.early_spread).abs()).mean(),
                                ((t.total - t.total_line).abs() < (t.total - t.early_total).abs()).mean()],
        "rmse_tuesday": [np.sqrt(((s.result - s.early_spread) ** 2).mean()), np.sqrt(((t.total - t.early_total) ** 2).mean())],
        "rmse_close": [np.sqrt(((s.result - s.spread_line) ** 2).mean()), np.sqrt(((t.total - t.total_line) ** 2).mean())],
    }).round(3).to_markdown(index=False), "",
        "`close_more_accurate` counts games where the close was strictly closer to the result (ties excluded from neither side).", ""]

    # Q1: does the model's edge vs Tuesday predict the move?
    rows = []
    for frame, kind, base, cols in ((s, "side", "early_spread", [c for c in s if c.startswith("pred_")]),
                                    (t, "total", "early_total", [c for c in t if c.startswith("pred_")])):
        for c in cols:
            edge = frame[c] - frame[base]
            r, p = stats.pearsonr(edge, frame.move)
            slope = np.polyfit(edge, frame.move, 1)[0]
            rmse_model = np.sqrt(((frame["result" if kind == "side" else "total"] - frame[c]) ** 2).mean())
            rows.append(dict(market=kind, model=c, r_edge_vs_move=r, slope=slope, p=p, model_rmse=rmse_model))
    q1 = pd.DataFrame(rows); q1["p_holm"] = holm(q1.p)
    md += ["## Q1. Does model edge vs Tuesday line predict where the line moves?",
           "slope = points of closing-line movement per point of model edge (0 = no information; "
           "1 = the market moves fully to the model).", q1.round(4).to_markdown(index=False), ""]

    # Q2: bets at best Tuesday number
    rows, keep = [], {}
    for frame, kind, cols in ((s, "side", [c for c in s if c.startswith("pred_")]),
                              (t, "total", [c for c in t if c.startswith("pred_")])):
        for c in cols:
            for thr in THR:
                b = bets(frame, c, thr, kind)
                n = int((~b.push).sum()); w = int(b.win.sum())
                clv_t = stats.ttest_1samp(b.clv, 0) if len(b) > 2 else None
                rows.append(dict(market=kind, model=c, thr=thr, bets=len(b),
                                 win_pct=w / n if n else np.nan, roi=b.pnl.mean(),
                                 p_roi=stats.binomtest(w, n, .5238, alternative="greater").pvalue if n else np.nan,
                                 mean_clv=b.clv.mean(), clv_pos_rate=(b.clv > 0).mean(),
                                 p_clv=(clv_t.pvalue / 2 if clv_t is not None and clv_t.statistic > 0 else 1.0)))
                keep[(kind, c, thr)] = b
    q2 = pd.DataFrame(rows)
    q2["p_roi_holm"] = holm(q2.p_roi.fillna(1)); q2["p_clv_holm"] = holm(q2.p_clv.fillna(1))
    md += ["## Q2. Betting the best Tuesday number", q2.round(4).to_markdown(index=False), ""]

    # line shopping alone: always taking the best number vs the consensus
    shop = pd.DataFrame({
        "side": ["home", "away", "over", "under"],
        "avg_extra_pts_vs_consensus": [(s.early_spread - s.best_home_line).mean(), (s.best_away_line - s.early_spread).mean(),
                                       (t.early_total - t.best_over_line).mean(), (t.best_under_line - t.early_total).mean()]})
    md += ["## Line shopping: extra points from the best book vs the median book (Tuesday)",
           shop.round(3).to_markdown(index=False), ""]

    # by-season for the best CLV config
    best = q2.sort_values("mean_clv", ascending=False).iloc[0]
    b = keep[(best.market, best.model, best.thr)]
    by = b.groupby("season").agg(bets=("pnl", "size"), roi=("pnl", "mean"), mean_clv=("clv", "mean")).round(3)
    md += [f"## By season — highest-CLV config ({best.market} {best.model} thr {best.thr}; chosen after the fact)",
           by.to_markdown(), ""]
    (ROOT / "reports/early_lines.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
