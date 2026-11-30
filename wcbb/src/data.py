"""Women's college basketball results + team box scores from sportsdataverse/wehoop-wbb-data (ESPN).

  python3 src/data.py            # download seasons 2015-2027 -> data/games.parquet
Season label = year the season ENDS (2027 = the 2026-27 season in progress).
One row per completed D-I game: date, home/away ids+names, neutral flag, scores,
possessions estimate from the team box (FGA - OREB + TOV + 0.475*FTA, averaged for both sides).
"""
import io
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
B = "https://raw.githubusercontent.com/sportsdataverse/wehoop-wbb-data/main/wbb"


def fetch(path):
    return pd.read_parquet(io.BytesIO(urllib.request.urlopen(f"{B}/{path}", timeout=180).read()))


def season(y):
    s = fetch(f"schedules/parquet/wbb_schedule_{y}.parquet")
    s = s[(s.status_type_completed == True) & s.home_score.notna()]  # noqa: E712
    g = pd.DataFrame({
        "game_id": s.id.astype(int), "season": y, "date": pd.to_datetime(s.date, utc=True).dt.tz_convert(None),
        "neutral": s.neutral_site.astype(bool), "home_id": s.home_id.astype(int), "away_id": s.away_id.astype(int),
        "home": s.home_display_name, "away": s.away_display_name,
        "home_score": s.home_score.astype(float), "away_score": s.away_score.astype(float),
        "season_type": s.season_type, "conf_game": s.conference_competition.astype(bool),
        "notes": s.notes_headline})
    try:
        t = fetch(f"team_box/parquet/team_box_{y}.parquet")
        t["poss"] = (t.field_goals_attempted - t.offensive_rebounds + t.turnovers.fillna(t.total_turnovers)
                     + 0.475 * t.free_throws_attempted)
        p = t.groupby("game_id").poss.mean().rename("poss")
        g = g.merge(p, left_on="game_id", right_index=True, how="left")
    except Exception as e:  # box scores missing for a season -> tempo unknown
        print(y, "no team box:", e)
        g["poss"] = np.nan
    return g


def main(years):
    out = []
    for y in years:
        g = season(y); out.append(g); print(y, len(g), "games, poss known", round(g.poss.notna().mean(), 3), flush=True)
    d = pd.concat(out, ignore_index=True).drop_duplicates("game_id").sort_values(["date", "game_id"])
    d.to_parquet(ROOT / "data/games.parquet")
    print("saved", d.shape)


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or list(range(2015, 2028)))
