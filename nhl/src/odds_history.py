"""Pinnacle NHL moneylines (The Odds API historical), one snapshot per day at 22:30 UTC, 2024-25 and 2025-26 seasons.
Games starting before the snapshot are dropped (no in-game prices). ~10 credits per snapshot (1 market x 1 region).
  ODDS_API_KEY=... python3 nhl/src/odds_history.py   -> nhl/data/pinnacle_ml.parquet
"""
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw_odds"
RANGES = [(date(2024, 10, 4), date(2025, 4, 17)), (date(2025, 10, 7), date(2026, 4, 16))]


def imp(o):
    return 100 / (o + 100) if o > 0 else -o / (-o + 100)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    rows = []
    for a, b in RANGES:
        d = a
        while d <= b:
            f = RAW / f"{d}.json"
            if not f.exists():
                q = urllib.parse.urlencode(dict(apiKey=os.environ["ODDS_API_KEY"], regions="eu", markets="h2h",
                                                bookmakers="pinnacle", oddsFormat="american", date=f"{d}T22:30:00Z"))
                for k in range(4):
                    try:
                        with urllib.request.urlopen(f"https://api.the-odds-api.com/v4/historical/sports/icehockey_nhl/odds?{q}", timeout=60) as r:
                            f.write_text(r.read().decode()); rem = r.headers.get("x-requests-remaining"); break
                    except Exception as e:
                        time.sleep(3 * (k + 1)); rem = None
                time.sleep(0.2)
            j = json.loads(f.read_text()) if f.exists() else {}
            snap = pd.Timestamp(j.get("timestamp", f"{d}T22:30:00Z"))
            for ev in j.get("data", []):
                if pd.Timestamp(ev["commence_time"]) <= snap:
                    continue
                for bk in ev.get("bookmakers", []):
                    for m in bk["markets"]:
                        o = {x["name"]: x["price"] for x in m["outcomes"]}
                        if ev["home_team"] in o and ev["away_team"] in o:
                            ph, pa = imp(o[ev["home_team"]]), imp(o[ev["away_team"]])
                            rows.append(dict(commence=ev["commence_time"], home=ev["home_team"], away=ev["away_team"],
                                             home_ml=o[ev["home_team"]], away_ml=o[ev["away_team"]], p_home=ph / (ph + pa)))
            d += timedelta(days=1)
        print("done range", a, b, len(rows), flush=True)
    pd.DataFrame(rows).drop_duplicates(["commence", "home"], keep="last").to_parquet(ROOT / "data/pinnacle_ml.parquet")
    print("saved", len(rows))


if __name__ == "__main__":
    main()
