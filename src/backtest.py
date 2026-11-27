"""Walk-forward backtest for NFL sides (spread) and totals.

Protocol (fixed before looking at any results):
  * For each test season S, models train only on seasons < S (walk-forward).
  * DEV  = test seasons 2010-2021: used to choose model + edge threshold.
  * HOLD = test seasons 2022-2026: scored once with the DEV-chosen config.
  * Bets are graded at the CLOSING line with the listed juice (-110 if missing).
    That means CLV is zero by construction — see README.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DEV = range(2010, 2022)
HOLD = range(2022, 2027)
THRESHOLDS = [0.0, 1.0, 1.5, 2.0, 3.0]

CTX = ["neutral", "div", "rest_diff", "h_qb_change", "a_qb_change"]
SIDE_FEATS = {
    "elo": ["elo_diff"],
    "epa": ["diff_epa", "diff_epa_n", "diff_sr", "diff_pass_epa", "diff_rush_epa"] + CTX,
    "epa_elo": ["elo_diff", "diff_epa", "diff_epa_n", "diff_sr", "diff_pass_epa",
                "diff_rush_epa"] + CTX,
}
TOT_FEATS = ["sum_epa", "sum_epa_n", "sum_sr", "sum_pass_epa", "sum_rush_epa",
             "dome", "div"]   # no wind: nflverse wind is game-time (look-ahead) and often missing


def payout(odds):
    """Profit on a 1-unit stake at American odds."""
    odds = np.where(np.isnan(odds), -110, odds)
    return np.where(odds > 0, odds / 100, 100 / -odds)


def devig(h, a):
    ih = np.where(h > 0, 100 / (h + 100), -h / (-h + 100))
    ia = np.where(a > 0, 100 / (a + 100), -a / (-a + 100))
    return ih / (ih + ia)


def fit_predict(train, test, feats, target, kind, base_col):
    """kind: 'raw' predicts target directly; 'resid' predicts target - market."""
    y = train[target] - (train[base_col] if kind == "resid" else 0)
    m = make_pipeline(StandardScaler(), Ridge(alpha=50.0 if kind == "resid" else 1.0))
    m.fit(train[feats], y)
    p = m.predict(test[feats])
    if kind == "resid":
        # Line misses are right-skewed for totals (mean +0.7, median 0): a least-squares fit
        # chases the mean and leans to overs. Bets win on the MEDIAN side, so re-centre the
        # intercept on the median residual of the training data.
        p = p + (np.median(y - m.predict(train[feats])))
    return p + (test[base_col].values if kind == "resid" else 0)


def walk_forward(df, seasons, market, target, feats_map, kinds=("raw", "resid")):
    out = []
    for s in seasons:
        tr = df[(df.season < s) & df[target].notna() & df[market].notna()]
        te = df[(df.season == s) & df[target].notna() & df[market].notna()]
        if te.empty:
            continue
        te = te.copy()
        for name, feats in feats_map.items():
            for k in kinds:
                te[f"pred_{name}_{k}"] = fit_predict(tr, te, feats, target, k, market)
        out.append(te)
    return pd.concat(out, ignore_index=True)


def grade_sides(te, pred_col, thr):
    edge = te[pred_col] - te.spread_line          # +: model likes home more than market
    pick = edge.abs() >= thr
    t = te[pick].copy()
    e = edge[pick]
    home = e > 0
    margin_vs_line = t.result - t.spread_line
    push = margin_vs_line == 0
    win = np.where(home, margin_vs_line > 0, margin_vs_line < 0)
    odds = np.where(home, t.home_spread_odds, t.away_spread_odds)
    pnl = np.where(push, 0.0, np.where(win, payout(odds), -1.0))
    return pd.DataFrame({"game_id": t.game_id, "season": t.season, "week": t.week,
                         "edge": e, "side": np.where(home, "home", "away"),
                         "win": win & ~push, "push": push, "pnl": pnl})


def grade_totals(te, pred_col, thr):
    edge = te[pred_col] - te.total_line
    pick = edge.abs() >= thr
    t = te[pick]; e = edge[pick]
    over = e > 0
    d = t.total - t.total_line
    push = d == 0
    win = np.where(over, d > 0, d < 0)
    odds = np.where(over, t.over_odds, t.under_odds)
    pnl = np.where(push, 0.0, np.where(win, payout(odds), -1.0))
    return pd.DataFrame({"game_id": t.game_id, "season": t.season, "week": t.week,
                         "edge": e, "side": np.where(over, "over", "under"),
                         "win": win & ~push, "push": push, "pnl": pnl})


def summarize(b):
    n = int((~b.push).sum())
    w = int(b.win.sum())
    roi = b.pnl.sum() / len(b) if len(b) else np.nan
    # bootstrap 95% CI on ROI, resampling by week to respect within-week correlation
    rng = np.random.default_rng(0)
    groups = [g.pnl.values for _, g in b.groupby(["season", "week"])]
    boots = []
    for _ in range(2000):
        idx = rng.integers(0, len(groups), len(groups))
        x = np.concatenate([groups[i] for i in idx]) if groups else np.array([])
        boots.append(x.mean() if len(x) else np.nan)
    lo, hi = np.nanpercentile(boots, [2.5, 97.5]) if groups else (np.nan, np.nan)
    p = stats.binomtest(w, n, 0.5238, alternative="greater").pvalue if n else np.nan
    return dict(bets=len(b), win_pct=w / n if n else np.nan, roi=roi,
                roi_lo=lo, roi_hi=hi, p_vs_breakeven=p)


def accuracy(te, cols, target, market):
    rows = []
    for c in [market] + cols:
        err = te[target] - te[c]
        rows.append(dict(model=c, mae=err.abs().mean(), rmse=np.sqrt((err ** 2).mean())))
    return pd.DataFrame(rows)


def win_prob_brier(te, cols, sigma=13.5):
    played = te[te.result != 0]
    y = (played.result > 0).astype(float)
    res = []
    mk = played.home_ml.notna() & played.away_ml.notna()
    if mk.any():
        pm = devig(played.home_ml[mk].values, played.away_ml[mk].values)
        res.append(dict(model="market_moneyline", n=int(mk.sum()),
                        brier=np.mean((pm - y[mk]) ** 2)))
    for c in ["spread_line"] + cols:
        p = stats.norm.cdf(played[c][mk] / sigma)
        res.append(dict(model=c, n=int(mk.sum()), brier=np.mean((p - y[mk]) ** 2)))
    return pd.DataFrame(res)
