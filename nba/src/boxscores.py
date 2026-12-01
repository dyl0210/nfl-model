"""Player box scores for every completed 2026-27 regular-season game (ESPN summary API, free).
Output nba/data/box.parquet: game id, date, team, player, minutes, pts/reb/ast/stl/blk/3pm, starter flag."""
import json
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/box"


def get(u):
    for a in range(6):
        try:
            return json.load(urllib.request.urlopen(u, timeout=40))
        except Exception:
            time.sleep(2 * (a + 1))
    return {}


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    s = pd.read_parquet(ROOT / "data/schedule.parquet")
    s = s[s.hs.notna()]
    rows = []
    for g in s.itertuples():
        f = RAW / f"{g.id}.json"
        if not f.exists():
            j = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={g.id}")
            f.write_text(json.dumps(j.get("boxscore", {}))); time.sleep(0.15)
        b = json.loads(f.read_text())
        for tm in b.get("players", []):
            team = tm["team"]["abbreviation"]
            st = tm["statistics"][0]
            keys = st.get("keys") or st.get("names")
            for a in st.get("athletes", []):
                if a.get("didNotPlay") or not a.get("stats"):
                    rows.append(dict(game=g.id, date=g.date, team=team, player=a["athlete"]["displayName"], min=0.0,
                                     dnp=True, starter=a.get("starter", False)))
                    continue
                v = dict(zip(keys, a["stats"]))
                def num(k, part=0):
                    try:
                        return float(str(v.get(k, "0")).replace("+", "").split("-")[part])
                    except (ValueError, IndexError):
                        return 0.0
                rows.append(dict(game=g.id, date=g.date, team=team, player=a["athlete"]["displayName"],
                                 min=num("minutes"), pts=num("points"), reb=num("rebounds"), ast=num("assists"),
                                 stl=num("steals"), blk=num("blocks"),
                                 tpm=num("threePointFieldGoalsMade-threePointFieldGoalsAttempted"),
                                 fga=num("fieldGoalsMade-fieldGoalsAttempted", 1), fta=num("freeThrowsMade-freeThrowsAttempted", 1),
                                 oreb=num("offensiveRebounds"), tov=num("turnovers"), pf=num("fouls"),
                                 dnp=False, starter=a.get("starter", False)))
    d = pd.DataFrame(rows)
    d.to_parquet(ROOT / "data/box.parquet")
    print(len(d), "player-games;", d.game.nunique(), "games")


if __name__ == "__main__":
    main()
