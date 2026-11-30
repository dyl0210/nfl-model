"""Historical NCAAB spreads + totals from The Odds API (paid plan), one snapshot per game day
at 15:00 UTC (10 AM ET), before nearly every tip-off. 20 credits per snapshot (1 region x 2 markets).
Cached in data/odds_raw/ (never paid twice); future dates are skipped.

  ODDS_API_KEY=... python3 src/odds_history.py 2025 2026 2027     # season = year it ends
Output: data/odds.parquet — one row per game: commence time, home/away (Odds API names),
consensus (median) home spread & total, best prices, number of books.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/odds_raw"
URL = "https://api.the-odds-api.com/v4/historical/sports/basketball_ncaab/odds"
SEASONS = {2025: ("2024-11-04", "2025-04-07"), 2026: ("2025-11-03", "2026-04-06"), 2027: ("2026-11-02", "2027-04-05")}


def snap(day):
    f = RAW / f"{day}.json"
    if f.exists():
        return json.loads(f.read_text())
    q = urllib.parse.urlencode(dict(apiKey=os.environ["ODDS_API_KEY"], regions="us", markets="spreads,totals",
                                    oddsFormat="american", date=f"{day}T15:00:00Z"))
    for a in range(5):
        try:
            with urllib.request.urlopen(f"{URL}?{q}", timeout=60) as r:
                body = r.read(); rem = r.headers.get("x-requests-remaining")
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503):
                time.sleep(3 * (a + 1)); continue
            raise
    f.write_bytes(body)
    print(day, "credits left", rem, flush=True)
    return json.loads(body)


def parse(d, day):
    rows = []
    for ev in d.get("data", []):
        ct = pd.Timestamp(ev["commence_time"])
        if ct.strftime("%Y-%m-%d") not in (day, (pd.Timestamp(day) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")):
            continue
        sp, tot = [], []
        for b in ev.get("bookmakers", []):
            for m in b.get("markets", []):
                for o in m["outcomes"]:
                    if m["key"] == "spreads" and o["name"] == ev["home_team"]:
                        sp.append(o["point"])
                    if m["key"] == "totals" and o["name"] == "Over":
                        tot.append(o["point"])
        if not sp and not tot:
            continue
        rows.append(dict(odds_id=ev["id"], commence=ct, snap_day=day, home=ev["home_team"], away=ev["away_team"],
                         home_spread=float(np.median(sp)) if sp else np.nan,     # e.g. -5.5 = home favoured by 5.5
                         total=float(np.median(tot)) if tot else np.nan,
                         n_books=len(sp)))
    return rows


def main(seasons):
    RAW.mkdir(parents=True, exist_ok=True)
    today = pd.Timestamp.utcnow().tz_localize(None).normalize()
    rows = []
    for s in seasons:
        a, b = SEASONS[s]
        for day in pd.date_range(a, b):
            if day >= today:
                break
            ds = day.strftime("%Y-%m-%d")
            rows += parse(snap(ds), ds)
    o = pd.DataFrame(rows).sort_values("commence").drop_duplicates("odds_id", keep="first")
    o.to_parquet(ROOT / "data/odds.parquet")
    print("saved", o.shape)


if __name__ == "__main__":
    main([int(x) for x in sys.argv[1:]] or [2025, 2026, 2027])
