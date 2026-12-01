"""One command, one report: rerun every board and list today's edges + your exposure + CLV.

  python3 tracking/daily.py           -> tracking/daily_plays.md
Boards: NFL win totals, NFL season futures (playoffs/divisions), NFL season player props, NBA steals (blend + injuries),
NBA stat leaders, CLV. Only edges >= MIN_EDGE with spread <= MAX_SPREAD are listed. Exposure groups your real
positions (futures/positions.csv) by team and direction so concentration is visible.
"""
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GAMES = Path("/tmp/nflverse_games.csv")
MIN_EDGE, MAX_SPREAD = 0.04, 0.10


def run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=1800)
    return r.returncode == 0


def top(df, cols, n=10):
    return df[cols].head(n).round(3).to_markdown(index=False) if len(df) else "_none_"


def main():
    subprocess.run(["curl", "-s", "-o", str(GAMES), "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"])
    stats = Path("/tmp/stats_player_week.parquet")
    subprocess.run(["curl", "-sL", "-o", str(stats), "https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_2026.parquet"])
    ok = {
        "win totals": run([sys.executable, "futures/win_totals.py", str(GAMES), "live"]),
        "season futures": run([sys.executable, "futures/season_futures.py", str(GAMES)]),
        "season props": run([sys.executable, "futures/season_props.py", str(stats), str(GAMES)]),
        "nba data": run([sys.executable, "nba/src/data.py", "schedule"]) and run([sys.executable, "nba/src/boxscores.py"]),
        "steals": run([sys.executable, "nba/src/stocks_v2.py", "live"]),
        "stat leaders": run([sys.executable, "nba/src/stat_leaders.py", "board"]),
        "clv": run([sys.executable, "tracking/clv.py"]),
    }
    md = [f"# Daily plays — {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
          "Edges are after Kalshi fees, worst case across model scenarios where applicable. Limit orders only.", "",
          "Board status: " + ", ".join(f"{k} {'ok' if v else 'FAILED'}" for k, v in ok.items()), ""]
    f = ROOT / "futures/win_totals_board.csv"
    if f.exists():
        d = pd.read_csv(f); d = d[(d.edge >= MIN_EDGE) & ((d.ask - d.bid) <= MAX_SPREAD)]
        md += ["## NFL win totals", top(d, ["team", "wins_now", "line", "fair", "fair_range", "bid", "ask", "best", "edge"]), ""]
    f = ROOT / "futures/season_futures_board.csv"
    if f.exists():
        d = pd.read_csv(f); d = d[(d.edge >= MIN_EDGE) & (d.spread <= MAX_SPREAD)]
        md += ["## NFL playoffs / divisions / seeds", top(d, ["market", "fair", "fair_range", "bid", "ask", "best", "edge"]), ""]
    f = ROOT / "futures/season_props_board.csv"
    if f.exists():
        d = pd.read_csv(f); d = d[(d.edge >= MIN_EDGE) & (d.spread <= MAX_SPREAD) & (d.flag.isna() | (d.flag == "")) & (d.vol >= 500)]
        md += ["## NFL season player props (check news before playing: QB changes / injuries are invisible to the sim)",
               top(d, ["player", "stat", "line", "so_far", "proj", "fair", "bid", "ask", "best", "edge"]), ""]
    boards = sorted((ROOT / "nba/paper").glob("stocks_v2_board_*.csv"))
    if boards:
        d = pd.read_csv(boards[-1]); d = d[(d.stat == "stl") & (d.best >= 0.02) & (d.spread <= 0.06)].sort_values("best", ascending=False)
        md += [f"## NBA steals tonight (blend of model + Kalshi, injury report applied; {boards[-1].name})",
               top(d, ["market", "game", "proj_min", "raw_model", "model", "bid", "ask", "edge_yes", "edge_no"], 12), ""]
    f = ROOT / "nba/paper/stat_leaders_board.csv"
    if f.exists():
        d = pd.read_csv(f); d = d[(d.edge >= MIN_EDGE) & (d.spread <= MAX_SPREAD) & d.in_model]
        md += ["## NBA stat leaders (settle July — capital locked)", top(d, ["stat", "player", "now", "model", "bid", "ask", "best", "edge"]), ""]
    # exposure
    f = ROOT / "futures/positions.csv"
    if f.exists():
        p = pd.read_csv(f)
        p["team"] = p.market.str.extract(r"\((\w[\w ]*?) \d")[0]
        p["direction"] = p.side.map({"NO": "under / against", "YES": "over / for"})
        md += ["## Your exposure (real positions)", p.groupby(["team", "direction"]).size().rename("tickets").to_frame().to_markdown(), "",
               f"{(p.side == 'NO').sum()} of {len(p)} tickets are NO (unders). Balance new adds toward YES/overs where edges allow.", ""]
    f = ROOT / "tracking/clv_report.csv"
    if f.exists():
        c = pd.read_csv(f)
        s = c.groupby("strategy").agg(picks=("clv", "size"), avg_clv=("clv", "mean"), beat_close=("clv", lambda v: (v > 0).mean()))
        md += ["## CLV (are we beating the closing price?)", s.round(3).to_markdown(), ""]
    (ROOT / "tracking/daily_plays.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
