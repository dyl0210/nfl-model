"""Download nflverse play-by-play and reduce it to one row per team-game.

Output: data/team_games.parquet with offensive/defensive efficiency per team per game.
Only plays with EPA, from regular season + postseason, are kept.
"""
import io
import sys
import urllib.request
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

DATA = Path(__file__).resolve().parents[1] / "data"
URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{y}.parquet"
COLS = ["game_id", "season", "week", "posteam", "defteam", "epa", "success",
        "pass", "rush", "play_type", "qb_dropback", "wp", "qtr", "half_seconds_remaining"]


def team_game(y: int) -> pd.DataFrame:
    raw = urllib.request.urlopen(URL.format(y=y), timeout=120).read()
    t = pq.read_table(io.BytesIO(raw), columns=COLS).to_pandas()
    p = t[t.epa.notna() & t.posteam.notna() & t.play_type.isin(["pass", "run"])].copy()
    # "Neutral" situations: drop garbage time (win prob outside 10–90%) except 1st half
    p["neutral"] = (p.wp.between(0.1, 0.9)) | (p.qtr <= 2)
    p["pass_epa"] = p.epa.where(p["pass"] == 1)
    p["rush_epa"] = p.epa.where(p["rush"] == 1)
    p["epa_n"] = p.epa.where(p.neutral)
    g = p.groupby(["game_id", "season", "week", "posteam", "defteam"]).agg(
        plays=("epa", "size"), epa=("epa", "mean"), epa_n=("epa_n", "mean"),
        sr=("success", "mean"), pass_epa=("pass_epa", "mean"),
        rush_epa=("rush_epa", "mean"), pass_rate=("pass", "mean"),
    ).reset_index()
    return g


if __name__ == "__main__":
    years = range(int(sys.argv[1]) if len(sys.argv) > 1 else 2006, 2027)
    frames = []
    for y in years:
        frames.append(team_game(y))
        print(y, len(frames[-1]), flush=True)
    out = pd.concat(frames, ignore_index=True)
    out.to_parquet(DATA / "team_games.parquet")
    print("saved", out.shape)
