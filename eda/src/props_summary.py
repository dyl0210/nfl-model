"""One-table comparison of NBA player-prop series (pre-game quotes): which markets are least efficient?

Per series (and per ladder rung group, and by line size within the series):
  calib_gap   = actual YES hit rate - average pre-game mid (negative = overs overpriced)
  YES_taker   = buy the over at the ask
  NO_taker    = buy the under at 1 - bid
  NO_maker    = post a NO bid at 1 - ask and get filled (fill ASSUMED; maker fee 0.0175 P(1-P)); upper bound
95% CI by bootstrapping games.  python3 eda/src/props_summary.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from analyze import boot, fee, load, rungs  # noqa: E402

SERIES = {"KXNBAPTS": "points", "KXNBAREB": "rebounds", "KXNBAAST": "assists", "KXNBAPRA": "pts+reb+ast",
          "KXNBASTL": "steals", "KXNBABLK": "blocks", "KXNBA2D": "double-double", "KXNBA3D": "triple-double"}


def strat(d, kind):
    t = d.copy()
    if kind == "YES_taker":
        t["price"] = t.ask; t["w"] = t.won; t["cost"] = t.price + fee(t.price)
    elif kind == "NO_taker":
        t["price"] = 1 - t.bid; t["w"] = 1 - t.won; t["cost"] = t.price + fee(t.price)
    else:
        t["price"] = 1 - t.ask; t["w"] = 1 - t.won; t["cost"] = t.price + 0.0175 * t.price * (1 - t.price)
    t["pnl"] = t.w - t.cost
    return t


def row(name, d):
    out = dict(market=name, n=len(d), games=d.event.nunique(), avg_spread=(d.ask - d.bid).mean(),
               calib_gap=d.won.mean() - d.mid.mean())
    for k in ("YES_taker", "NO_taker", "NO_maker"):
        t = strat(d, k)
        lo, hi = boot(t, 500)
        out[k] = t.pnl.sum() / t.cost.sum()
        out[k + "_ci"] = f"[{lo:+.3f},{hi:+.3f}]"
    return out


NHL = {"KXNHLGOAL": "goals", "KXNHLPTS": "points", "KXNHLAST": "assists", "KXNHLSAVE": "goalie saves",
       "KXNHLFIRSTGOAL": "first goal"}


NFL = {"KXNFLRSHYDS": "rushing yards", "KXNFLRECYDS": "receiving yards", "KXNFLPASSYDS": "passing yards",
       "KXNFLPASSTDS": "passing TDs", "KXNFLTD": "touchdowns", "KXNFLREC": "receptions", "KXNFLRRYDS": "rush+rec yards",
       "KXNFLFIRSTTD": "first TD scorer"}


def main(league="nba"):
    series = {"nhl": NHL, "nfl": NFL}.get(league, SERIES)
    rows, rung_rows, size_rows = [], [], []
    for s, name in series.items():
        if not (ROOT / f"data/{s}.parquet").exists():
            continue
        d = load(s)
        if d.empty:
            continue
        rows.append(row(name, d))
        if d["sub"].str.contains(r":\s*\d+\+", regex=True).mean() > 0.5:
            r = rungs(d)
            for lab, m in (("lowest line", r.rung == 1), ("middle", (r.rung > 1) & (r.rung < r.n_rungs)),
                           ("highest line", (r.rung == r.n_rungs) & (r.n_rungs > 1))):
                if m.sum() >= 100:
                    rung_rows.append(row(f"{name} / {lab}", r[m]))
            for lab, m in (("YES priced <20c", r.mid < .2), ("20-50c", (r.mid >= .2) & (r.mid < .5)), ("50c+", r.mid >= .5)):
                if m.sum() >= 100:
                    size_rows.append(row(f"{name} / {lab}", r[m]))
    pd.set_option("display.width", 250)
    md = [f"# {league.upper()} player props on Kalshi — which are least efficient?", "",
          "Pre-game quotes (leak-safe, ~30 min before tip), spread <= 10c, Kalshi fees included. NO_maker assumes your "
          "resting NO bid at (1 - ask) gets filled — an upper bound, adverse selection not captured.", "",
          "## By market", pd.DataFrame(rows).round(3).to_markdown(index=False), "",
          "## By ladder position", pd.DataFrame(rung_rows).round(3).to_markdown(index=False), "",
          "## By price of the YES (over)", pd.DataFrame(size_rows).round(3).to_markdown(index=False), ""]
    (ROOT / f"reports/props_summary{'' if league == 'nba' else '_' + league}.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main(*sys.argv[1:])
