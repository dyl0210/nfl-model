"""Efficiency model vs the 10 AM ET market line (The Odds API consensus).

Protocol (fixed before seeing results):
  DEV  = 2024-25 season: choose the shrink factor k in  final = line + k*(model - line)  and the edge
         threshold (best DEV ROI with >= 300 bets).
  HOLD = 2025-26 season: scored once.  2026-27 so far is left for paper trading.
Bets graded at -110 against the 10 AM line (prices weren't stored; -110 is the standard).
Writes reports/summary.md.
"""
import difflib
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
K_GRID = [0.1, 0.2, 0.3, 0.5, 1.0]
THR = [1.0, 2.0, 3.0, 4.0]


def nn(s):
    s = s.lower().replace("&", "and").replace("st.", "state").replace("'", "")
    return re.sub(r"[^a-z]", "", s)


def join():
    g = pd.read_parquet(ROOT / "data/preds.parquet")
    o = pd.read_parquet(ROOT / "data/odds.parquet")
    o["day"] = o.commence.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    g["day_et"] = g.date.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    names = sorted(set(g.home) | set(g.away))
    key = {nn(n): n for n in names}
    cache = {}

    def to_espn(n):
        if n in cache:
            return cache[n]
        k = nn(n)
        hit = k if k in key else (difflib.get_close_matches(k, key.keys(), n=1, cutoff=0.88) or [None])[0]
        cache[n] = key[hit] if hit else None
        return cache[n]

    o["h"], o["a"] = o.home.map(to_espn), o.away.map(to_espn)
    j = g.merge(o[["day", "h", "a", "home_spread", "total", "n_books", "commence"]],
                left_on=["day_et", "home", "away"], right_on=["day", "h", "a"], how="inner")
    # also allow home/away flipped by the books on neutral courts
    flip = g.merge(o[["day", "h", "a", "home_spread", "total", "n_books", "commence"]],
                   left_on=["day_et", "away", "home"], right_on=["day", "h", "a"], how="inner")
    flip["home_spread"] = -flip.home_spread
    j = pd.concat([j, flip[~flip.game_id.isin(j.game_id)]], ignore_index=True)
    j["line_margin"] = -j.home_spread          # market's expected home margin
    j["margin"] = j.home_score - j.away_score
    j["pts"] = j.home_score + j.away_score
    unmatched = len(o[o.day >= g.day_et.min()]) - len(j)
    return j, cache, unmatched


def grade(x, pred, line, actual, thr):
    edge = x[pred] - x[line]
    t = x[edge.abs() >= thr]
    e = edge[edge.abs() >= thr]
    d = (t[actual] - t[line]) * np.sign(e)
    n, w = int((d != 0).sum()), int((d > 0).sum())
    pnl = np.where(d == 0, 0, np.where(d > 0, 100 / 110, -1))
    return dict(bets=n, win_pct=w / max(n, 1), roi=pnl.mean() if len(pnl) else np.nan,
                p=stats.binomtest(w, n, 0.5238, alternative="greater").pvalue if n else np.nan)


def main():
    j, cache, unmatched = join()
    md = ["# NCAAB efficiency model vs 10 AM market line", "",
          f"Matched {len(j):,} games with a market line ({j.season.value_counts().sort_index().to_dict()}). "
          f"Unmatched odds rows: {unmatched:,} (mostly non-D-I / name mismatches).", ""]
    rows = []
    for s, x in j.groupby("season"):
        rows.append(dict(season=s, n=len(x), line_mae=(x.margin - x.line_margin).abs().mean(),
                         model_mae=(x.margin - x.pred_margin).abs().mean(),
                         total_line_mae=(x.pts - x.total).abs().mean(), model_total_mae=(x.pts - x.pred_total).abs().mean(),
                         corr_model_vs_line=np.corrcoef(x.pred_margin, x.line_margin)[0, 1]))
    md += ["## Accuracy (MAE, points)", pd.DataFrame(rows).round(3).to_markdown(index=False), ""]
    dev, hold = j[j.season == 2025].copy(), j[j.season == 2026].copy()
    grid = []
    for k in K_GRID:
        for x in (dev,):
            x["f"] = x.line_margin + k * (x.pred_margin - x.line_margin)
            x["ft"] = x.total + k * (x.pred_total - x.total)
            mae = (x.margin - x.f).abs().mean()
            for thr in THR:
                grid.append(dict(market="spread", k=k, thr=thr, dev_mae=mae, **grade(x, "f", "line_margin", "margin", thr)))
                grid.append(dict(market="total", k=k, thr=thr, dev_mae=(x.pts - x.ft).abs().mean(), **grade(x, "ft", "total", "pts", thr)))
    g = pd.DataFrame(grid)
    md += ["## DEV 2024-25 grid", g.round(4).to_markdown(index=False), "",
           f"Configs tried: {len(g)} (apply a multiple-testing haircut).", ""]
    for mk, pred, line, act in (("spread", "f", "line_margin", "margin"), ("total", "ft", "total", "pts")):
        c = g[(g.market == mk) & (g.bets >= 300)].sort_values("roi", ascending=False).iloc[0]
        hold["f"] = hold.line_margin + c.k * (hold.pred_margin - hold.line_margin)
        hold["ft"] = hold.total + c.k * (hold.pred_total - hold.total)
        h = grade(hold, pred, line, act, c.thr)
        md += [f"## HOLD 2025-26 ({mk}, scored once): k={c.k}, thr={c.thr}",
               pd.DataFrame([h]).round(4).to_markdown(index=False), ""]
        # by month and by early season
        hold["month"] = hold.date.dt.month
        mm = pd.DataFrame({m: grade(x, pred, line, act, c.thr) for m, x in hold.groupby("month")}).T
        md += [f"### HOLD {mk} by month", mm.round(4).to_markdown(), ""]
    (ROOT / "reports/summary.md").write_text("\n".join(md))
    j.to_parquet(ROOT / "data/joined.parquet")
    print("\n".join(md))


if __name__ == "__main__":
    main()
