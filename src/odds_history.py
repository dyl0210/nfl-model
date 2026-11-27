"""Early-week NFL spreads from The Odds API historical endpoint.

One snapshot per week, taken Tuesday 18:00 UTC before the week's first game
(two days before the Thursday opener) — after the previous week finishes, before
injury reports and most line movement. Cost: 20 credits per snapshot (1 region x 2 markets).

  ODDS_API_KEY=... python3 src/odds_history.py 2025 2026

Raw JSON is cached in data/odds_raw/ so no snapshot is ever paid for twice.
Output: data/early_lines.csv  (game_id, snapshot, early_spread [home perspective,
nflverse sign: + = home favoured], n_books, best_home_line, best_away_line).
The key is read from the environment only — never stored in the repo.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/odds_raw"
URL = "https://api.the-odds-api.com/v4/historical/sports/americanfootball_nfl/odds"
NAMES = {
    "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL", "Buffalo Bills": "BUF",
    "Carolina Panthers": "CAR", "Chicago Bears": "CHI", "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE",
    "Dallas Cowboys": "DAL", "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
    "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX", "Kansas City Chiefs": "KC",
    "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC", "Los Angeles Rams": "LA", "Miami Dolphins": "MIA",
    "Minnesota Vikings": "MIN", "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
    "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT", "San Francisco 49ers": "SF",
    "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB", "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
}


def snapshot_times(seasons):
    g = pd.read_csv(ROOT / "data/games.csv")
    g = g[g.season.isin(seasons) & (g.game_type == "REG")]
    g["gameday"] = pd.to_datetime(g.gameday)
    first = g.groupby(["season", "week"]).gameday.min()
    return {k: (d - pd.Timedelta(days=2)).strftime("%Y-%m-%dT18:00:00Z") for k, d in first.items()}


def fetch(ts, key):
    f = RAW / f"{ts.replace(':', '')}.json"
    if f.exists():
        return json.loads(f.read_text()), None
    q = urllib.parse.urlencode(dict(apiKey=key, regions="us", markets="spreads,totals",
                                    oddsFormat="american", date=ts))
    with urllib.request.urlopen(f"{URL}?{q}", timeout=60) as r:
        body = r.read(); remaining = r.headers.get("x-requests-remaining")
    RAW.mkdir(parents=True, exist_ok=True)
    f.write_bytes(body)
    return json.loads(body), remaining


def parse(snap, season, week, games):
    rows = []
    wk = games[(games.season == season) & (games.week == week)]
    for ev in snap.get("data", []):
        h, a = NAMES.get(ev["home_team"]), NAMES.get(ev["away_team"])
        m = wk[(wk.home_team == h) & (wk.away_team == a)]
        if m.empty:
            continue
        home_pts, away_pts, tots = [], [], []
        for bk in ev.get("bookmakers", []):
            for mk in bk.get("markets", []):
                if mk["key"] == "totals":
                    tots += [o["point"] for o in mk["outcomes"] if o["name"] == "Over"]
                if mk["key"] != "spreads":
                    continue
                for o in mk["outcomes"]:
                    (home_pts if o["name"] == ev["home_team"] else away_pts).append(o["point"])
        if not home_pts:
            continue
        rows.append(dict(game_id=m.game_id.iloc[0], snapshot=snap.get("timestamp"),
                         early_spread=-float(np.median(home_pts)),   # odds-api: home -3 => nflverse +3
                         n_books=len(home_pts),
                         best_home_line=-float(max(home_pts)),        # most points for a home bettor
                         best_away_line=-float(min(home_pts)),
                         early_total=float(np.median(tots)) if tots else np.nan,
                         best_over_line=float(min(tots)) if tots else np.nan,
                         best_under_line=float(max(tots)) if tots else np.nan))
    return rows


def main(seasons):
    key = os.environ["ODDS_API_KEY"]
    games = pd.read_csv(ROOT / "data/games.csv")
    rows = []
    now = pd.Timestamp.now(tz="UTC")
    for (s, w), ts in sorted(snapshot_times(seasons).items()):
        if pd.Timestamp(ts) > now:      # never pay for a snapshot that doesn't exist yet
            continue
        snap, rem = fetch(ts, key)
        r = parse(snap, s, w, games)
        rows += r
        print(s, w, ts, f"{len(r)} games", f"(credits left {rem})" if rem else "(cached)", flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "data/early_lines.csv", index=False)
    print("saved", out.shape)


if __name__ == "__main__":
    main([int(x) for x in sys.argv[1:]] or list(range(2020, 2027)))
