"""Slim nflverse play-by-play + snap counts for the whole-game simulator (cached in data/, gitignored parquet).
  python3 src/gsim/data.py        -> data/pbp_slim.parquet, data/snaps.parquet
"""
import io
import urllib.request
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
PBP = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{y}.parquet"
SNAP = "https://github.com/nflverse/nflverse-data/releases/download/snap_counts/snap_counts_{y}.parquet"
COLS = ["game_id", "season", "week", "game_date", "season_type", "posteam", "defteam", "home_team", "away_team",
        "play_type", "pass_attempt", "rush_attempt", "sack", "qb_scramble", "qb_kneel", "qb_spike", "two_point_attempt",
        "passer_player_id", "passer_player_name", "receiver_player_id", "receiver_player_name",
        "rusher_player_id", "rusher_player_name", "passing_yards", "receiving_yards", "rushing_yards", "yards_gained",
        "complete_pass", "interception", "pass_touchdown", "rush_touchdown", "td_player_id", "yardline_100",
        "fumble_lost", "posteam_score_post", "defteam_score_post", "home_score", "away_score"]
YEARS = range(2022, 2027)


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=300).read()


def pbp(refresh_current=False):
    f = ROOT / "data/pbp_slim.parquet"
    if f.exists() and not refresh_current:
        return pd.read_parquet(f)
    old = pd.read_parquet(f) if f.exists() else None
    out = []
    for y in YEARS:
        if old is not None and y < max(YEARS):
            out.append(old[old.season == y]); continue
        t = pq.read_table(io.BytesIO(get(PBP.format(y=y))), columns=COLS).to_pandas()
        out.append(t[t.season_type == "REG"])
    d = pd.concat(out, ignore_index=True)
    d.to_parquet(f)
    return d


def snaps(refresh_current=False):
    f = ROOT / "data/snaps.parquet"
    if f.exists() and not refresh_current:
        return pd.read_parquet(f)
    out = []
    for y in YEARS:
        t = pd.read_parquet(io.BytesIO(get(SNAP.format(y=y))))
        out.append(t)
    d = pd.concat(out, ignore_index=True)
    d.to_parquet(f)
    return d


if __name__ == "__main__":
    p = pbp(refresh_current=True); s = snaps(refresh_current=True)
    print(p.shape, p.game_date.max(), s.shape, s.columns.tolist())
