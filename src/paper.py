"""Forward test (paper trading) — no real money.

  python3 src/paper.py refresh   # re-download games.csv + current-season pbp, rebuild features
  python3 src/paper.py pick      # project upcoming games; log paper bets at the CURRENT line
  python3 src/paper.py grade     # grade settled bets, CLV vs closing line, running summary

Picks use the config chosen on DEV in run.py (reports/results.json). The line at
pick time is stored, so once the game closes we can measure real CLV.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))
import backtest as bt  # noqa: E402
import features  # noqa: E402
import fetch  # noqa: E402
import live_odds  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "paper/paper_trades.csv"
PROJ = ROOT / "paper/projections.csv"
GAMES_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
SIGMA = 13.5


def refresh():
    urllib.request.urlretrieve(GAMES_URL, ROOT / "data/games.csv")
    season = int(pd.read_csv(ROOT / "data/games.csv").season.max())
    tg = pd.read_parquet(ROOT / "data/team_games.parquet")
    tg = pd.concat([tg[tg.season != season], fetch.team_game(season)], ignore_index=True)
    tg.to_parquet(ROOT / "data/team_games.parquet")
    features.build()
    print("refreshed through season", season)


def config():
    r = json.loads((ROOT / "reports/results.json").read_text())
    return r["side"]["model"], r["side"]["thr"], r["total"]["model"], r["total"]["thr"]


def _fit_pred(df, train_mask, test_mask, model_col, target, market, feats_map):
    name, kind = model_col.replace("pred_", "").rsplit("_", 1)
    feats = feats_map[name]
    tr = df[train_mask & df[target].notna() & df[market].notna()]
    te = df[test_mask]
    return bt.fit_predict(tr, te, feats, target, kind, market)


def pick():
    df = pd.read_parquet(ROOT / "data/features.parquet")
    side_m, side_thr, tot_m, tot_thr = config()
    # If a live-odds pull exists, price upcoming games off the multi-book consensus and
    # take the best available number per side (line shopping). Otherwise use nflverse lines.
    best = pd.DataFrame()
    if os.environ.get("ODDS_API_KEY") and "--no-pull" not in sys.argv:
        live_odds.pull()
    snap = live_odds.latest()
    if snap is not None:
        best = live_odds.lines(snap, pd.read_csv(ROOT / "data/games.csv")).set_index("game_id")
        m = df.game_id.isin(best.index) & df.result.isna()
        df.loc[m, "spread_line"] = df.loc[m, "game_id"].map(best.spread)
        df.loc[m, "total_line"] = df.loc[m, "game_id"].map(best.total)
        print(f"using live odds pulled {best.pulled_at.iloc[0]} ({len(best)} games)")
    up = df.result.isna() & df.spread_line.notna() & df.total_line.notna()
    if not up.any():
        print("no upcoming games with lines"); return
    played = df.result.notna()
    u = df[up].copy()
    u["proj_margin"] = _fit_pred(df, played, up, side_m, "result", "spread_line", bt.SIDE_FEATS)
    u["proj_total"] = _fit_pred(df, played, up, tot_m, "total", "total_line", {"tot": bt.TOT_FEATS})
    u["proj_home_wp"] = stats.norm.cdf(u.proj_margin / SIGMA)
    u["side_edge"] = u.proj_margin - u.spread_line
    u["total_edge"] = u.proj_total - u.total_line
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    u["logged_at"] = now
    PROJ.parent.mkdir(exist_ok=True)
    keep = ["game_id", "gameday", "home", "away", "spread_line", "proj_margin", "side_edge",
            "total_line", "proj_total", "total_edge", "proj_home_wp", "logged_at"]
    u[keep].round(3).to_csv(PROJ, index=False)

    def taken(game_id, side, line, odds):
        """Best available number/price for this side from the live pull, if any."""
        if game_id in best.index and pd.notna(best.loc[game_id].get(f"best_{side}_line")):
            b = best.loc[game_id]
            return b[f"best_{side}_line"], b[f"best_{side}_price"], b[f"best_{side}_book"]
        return line, odds, "nflverse"

    new = []
    for r in u.itertuples():
        if abs(r.side_edge) >= side_thr:
            home = r.side_edge > 0
            side = "home" if home else "away"
            ln, od, bk = taken(r.game_id, side, r.spread_line,
                               r.home_spread_odds if home else r.away_spread_odds)
            new.append(dict(game_id=r.game_id, market="side", pick=r.home if home else r.away,
                            side=side, line_taken=ln, odds_taken=od, book=bk,
                            edge=round(r.side_edge, 2), model=side_m, logged_at=now))
        if abs(r.total_edge) >= tot_thr:
            over = r.total_edge > 0
            side = "over" if over else "under"
            ln, od, bk = taken(r.game_id, side, r.total_line, r.over_odds if over else r.under_odds)
            new.append(dict(game_id=r.game_id, market="total", pick=side,
                            side=side, line_taken=ln, odds_taken=od, book=bk,
                            edge=round(r.total_edge, 2), model=tot_m, logged_at=now))
    new = pd.DataFrame(new)
    if LOG.exists():
        old = pd.read_csv(LOG)
        # first logged line wins — never re-log a bet after the line moves
        new = new[~(new.game_id + new.market).isin(old.game_id + old.market)] if len(new) else new
        new = pd.concat([old, new], ignore_index=True)
    new.to_csv(LOG, index=False)
    print(u[keep].round(2).to_string(index=False))
    print(f"\npaper log: {len(new)} bets total -> {LOG}")


def grade():
    g = pd.read_csv(ROOT / "data/games.csv").set_index("game_id")
    if not LOG.exists():
        print("no paper trades yet"); return
    log = pd.read_csv(LOG)
    out = []
    for r in log.itertuples():
        x = g.loc[r.game_id]
        rec = r._asdict(); rec.pop("Index")
        if r.market == "side":
            close = x.spread_line
            # CLV in points from the bettor's side: home bettor gains if line moved toward home
            rec["clv_pts"] = (close - r.line_taken) if r.side == "home" else (r.line_taken - close)
            if pd.notna(x.result):
                d = (x.result - r.line_taken) * (1 if r.side == "home" else -1)
                rec["status"] = "push" if d == 0 else ("win" if d > 0 else "loss")
        else:
            close = x.total_line
            rec["clv_pts"] = (close - r.line_taken) if r.side == "over" else (r.line_taken - close)
            if pd.notna(x.total):
                d = (x.total - r.line_taken) * (1 if r.side == "over" else -1)
                rec["status"] = "push" if d == 0 else ("win" if d > 0 else "loss")
        rec["closing_line"] = close
        if rec.get("status"):
            rec["pnl"] = {"push": 0.0, "loss": -1.0}.get(rec["status"], float(bt.payout(np.array([r.odds_taken]))[0]))
        out.append(rec)
    res = pd.DataFrame(out)
    res.to_csv(ROOT / "paper/graded.csv", index=False)
    s = res.dropna(subset=["pnl"]) if "pnl" in res else res.iloc[0:0]
    print(f"bets logged {len(res)}, settled {len(s)}; mean CLV {res.clv_pts.mean():+.2f} pts")
    for m, b in s.groupby("market"):
        n = (b.status != "push").sum(); w = (b.status == "win").sum()
        roi = b.pnl.mean()
        se = b.pnl.std(ddof=1) / np.sqrt(len(b)) if len(b) > 1 else np.nan
        p = stats.binomtest(int(w), int(n), 0.5238, alternative="greater").pvalue if n else np.nan
        print(f"{m}: {w}-{n - w} ({w / max(n, 1):.1%}), ROI {roi:+.1%} ± {1.96 * se:.1%} (95% CI), "
              f"p vs breakeven {p:.3f}, mean CLV {b.clv_pts.mean():+.2f}")


if __name__ == "__main__":
    {"refresh": refresh, "pick": pick, "grade": grade}[sys.argv[1]]()
