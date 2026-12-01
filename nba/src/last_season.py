"""2025-26 regular-season player totals (ESPN) -> per-minute priors for 2026-27. Output nba/data/prior_2526.parquet"""
import json, time, urllib.request
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/box2526"; RAW.mkdir(parents=True, exist_ok=True)
def get(u):
    for a in range(5):
        try: return json.load(urllib.request.urlopen(u, timeout=40))
        except Exception: time.sleep(2 * (a + 1))
    return {}
ids, d = [], date(2025, 10, 21)
while d <= date(2026, 4, 12):
    j = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d:%Y%m%d}&limit=50")
    ids += [e["id"] for e in j.get("events", []) if e.get("season", {}).get("type") == 2 and e["competitions"][0]["status"]["type"]["completed"]]
    d += timedelta(days=1)
rows = []
for gid in ids:
    f = RAW / f"{gid}.json"
    if not f.exists():
        f.write_text(json.dumps(get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={gid}").get("boxscore", {}))); time.sleep(0.1)
    for tm in json.loads(f.read_text()).get("players", []):
        st = tm["statistics"][0]; keys = st.get("keys") or []
        for a in st.get("athletes", []):
            if a.get("didNotPlay") or not a.get("stats"): continue
            v = dict(zip(keys, a["stats"]))
            n = lambda k: float(str(v.get(k, "0")).replace("+", "").split("-")[0] or 0)
            rows.append(dict(player=a["athlete"].get("displayName") or a["athlete"].get("shortName", "?"), min=n("minutes"), pts=n("points"), reb=n("rebounds"), ast=n("assists"),
                             stl=n("steals"), blk=n("blocks"), tpm=n("threePointFieldGoalsMade-threePointFieldGoalsAttempted")))
p = pd.DataFrame(rows).groupby("player").sum()
p["gp"] = pd.DataFrame(rows).groupby("player").size()
p.to_parquet(ROOT / "data/prior_2526.parquet"); print(len(ids), "games,", len(p), "players")
