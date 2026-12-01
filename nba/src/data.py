"""NBA 2026-27 schedule/results from ESPN's public scoreboard API, and Pinnacle closing spreads
(The Odds API historical, one snapshot per day at 22:30 UTC = before almost every tip).
  python3 nba/src/data.py schedule            -> nba/data/schedule.parquet (free)
  ODDS_API_KEY=... python3 nba/src/data.py spreads   -> nba/data/spreads.parquet (~10 credits/day, cached per day)
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta, datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
START, END = date(2026, 10, 20), date(2027, 4, 12)


def get(u):
    for a in range(6):
        try:
            with urllib.request.urlopen(u, timeout=40) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(2 * (a + 1))
    return {}


def schedule():
    rows, d = [], START
    while d <= END:
        j = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d:%Y%m%d}&limit=50")
        for e in j.get("events", []):
            if e.get("season", {}).get("type") != 2:      # regular season only
                continue
            c = e["competitions"][0]
            tm = {x["homeAway"]: x for x in c["competitors"]}
            done = c["status"]["type"]["completed"]
            rows.append(dict(id=e["id"], date=pd.Timestamp(e["date"]), home=tm["home"]["team"]["abbreviation"],
                             away=tm["away"]["team"]["abbreviation"], home_name=tm["home"]["team"]["displayName"],
                             away_name=tm["away"]["team"]["displayName"], neutral=c.get("neutralSite", False),
                             note=(c.get("notes") or [{}])[0].get("headline", "") if c.get("notes") else "",
                             hs=int(tm["home"]["score"]) if done else None, as_=int(tm["away"]["score"]) if done else None))
        d += timedelta(days=1)
    s = pd.DataFrame(rows).drop_duplicates("id")
    s = s[~s.note.str.contains("Championship", case=False, na=False)]   # NBA Cup final does not count in standings
    s.to_parquet(ROOT / "data/schedule.parquet")
    print(len(s), "games;", s.hs.notna().sum(), "played; teams", s.home.nunique())


def spreads():
    RAW.mkdir(parents=True, exist_ok=True)
    out, d = [], START + timedelta(days=1)
    today = datetime.now(timezone.utc).date()
    while d < today:
        f = RAW / f"odds_{d}.json"
        if not f.exists():
            q = urllib.parse.urlencode(dict(apiKey=os.environ["ODDS_API_KEY"], regions="eu", markets="spreads",
                                            bookmakers="pinnacle", oddsFormat="american", date=f"{d}T22:30:00Z"))
            j = get(f"https://api.the-odds-api.com/v4/historical/sports/basketball_nba/odds?{q}")
            f.write_text(json.dumps(j)); time.sleep(0.3)
        j = json.loads(f.read_text())
        for ev in j.get("data", []):
            for b in ev.get("bookmakers", []):
                for m in b["markets"]:
                    o = {x["name"]: x.get("point") for x in m["outcomes"]}
                    if ev["home_team"] in o:
                        out.append(dict(commence=pd.Timestamp(ev["commence_time"]), home_name=ev["home_team"],
                                        away_name=ev["away_team"], home_spread=o[ev["home_team"]]))
        d += timedelta(days=1)
    x = pd.DataFrame(out).drop_duplicates(["commence", "home_name"], keep="last")
    x.to_parquet(ROOT / "data/spreads.parquet")
    print(len(x), "closing spreads")


if __name__ == "__main__":
    {"schedule": schedule, "spreads": spreads}[sys.argv[1]]()
