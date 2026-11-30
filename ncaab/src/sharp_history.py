"""Historical SHARP lines (Pinnacle + Circa) for the current season, two snapshots per day
(16:00 and 23:00 UTC = 11 AM / 6 PM ET), h2h + spreads + totals, regions us+eu (60 credits each).

  ODDS_API_KEY=... python3 src/sharp_history.py 2026-11-01 2026-11-29
Output: data/sharp_lines.parquet — one row per (snapshot, game, market, outcome, point) with the
no-vig fair probability per sharp book and their average. Cached in data/sharp_raw/.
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
sys.path.insert(0, str(ROOT.parent / "src"))
from sharp_board import imp, shin2  # noqa: E402

RAW = ROOT / "data/sharp_raw"
SHARPS = ["pinnacle", "circasports"]
URL = "https://api.the-odds-api.com/v4/historical/sports/basketball_ncaab/odds"


def snap(ts):
    f = RAW / f"{ts.replace(':', '')}.json"
    if f.exists():
        return json.loads(f.read_text())
    q = urllib.parse.urlencode(dict(apiKey=os.environ["ODDS_API_KEY"], regions="us,eu", markets="h2h,spreads,totals",
                                    oddsFormat="american", date=ts))
    for a in range(5):
        try:
            with urllib.request.urlopen(f"{URL}?{q}", timeout=60) as r:
                body = r.read(); rem = r.headers.get("x-requests-remaining")
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503):
                time.sleep(3 * (a + 1)); continue
            raise
    RAW.mkdir(parents=True, exist_ok=True)
    f.write_bytes(body)
    print(ts, "credits left", rem, flush=True)
    return json.loads(body)


def parse(d, ts):
    rows = []
    for ev in d.get("data", []):
        books = {b["key"]: {m["key"]: m["outcomes"] for m in b["markets"]} for b in ev["bookmakers"]}
        for s in SHARPS:
            for mkt, outs in books.get(s, {}).items():
                for o in outs:
                    if mkt == "h2h":
                        other = [x for x in outs if x["name"] != o["name"]]
                    elif mkt == "spreads":
                        other = [x for x in outs if x["name"] != o["name"] and x.get("point") == -o.get("point", 0)]
                    else:
                        other = [x for x in outs if x["name"] != o["name"] and x.get("point") == o.get("point")]
                    if not other:
                        continue
                    a, b = imp(o["price"]), imp(other[0]["price"])
                    fair = shin2(a, b) if mkt == "h2h" else a / (a + b)
                    rows.append(dict(snapshot=ts, commence=ev["commence_time"], home=ev["home_team"], away=ev["away_team"],
                                     book=s, market=mkt, name=o["name"], point=o.get("point"), fair=fair))
    return rows


def main(start, end):
    rows = []
    for day in pd.date_range(start, end):
        for hh in ("16:00:00", "23:00:00"):
            ts = f"{day:%Y-%m-%d}T{hh}Z"
            rows += parse(snap(ts), ts)
    x = pd.DataFrame(rows)
    x.to_parquet(ROOT / "data/sharp_lines.parquet")
    print("saved", x.shape, x.book.value_counts().to_dict())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
