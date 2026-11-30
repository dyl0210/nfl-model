"""Collect settled Kalshi sports event/news markets (next team, coach, awards, draft, trades, retire)."""
import json, re, sys, time, urllib.error, urllib.request
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
API = "https://api.elections.kalshi.com/trade-api/v2"
FAMILY = [("next_team", r"NEXTTEAM|NEXTEAM|NEXTTEAM"), ("coach", r"COACH|MANAGER"), ("award", r"MVP|OPOY|DPOY|ROY|COTY|HEISMAN|AWARD|CYYOUNG"),
          ("draft", r"DRAFT|FIRSTPICK"), ("trade", r"TRADE"), ("retire", r"RETIRE")]
def get(url):
    for a in range(8):
        try: return json.load(urllib.request.urlopen(url, timeout=30))
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(1.5 * (a + 1)); continue
            return {}
        except Exception: time.sleep(2)
    return {}
def family(t):
    for f, p in FAMILY:
        if re.search(p, t): return f
def main():
    s = json.load(open(sys.argv[1]))["series"]
    series = [(x["ticker"], family(x["ticker"])) for x in s if x.get("category") == "Sports" and family(x["ticker"])]
    rows = []
    for t, f in series:
        cur = ""
        for _ in range(20):
            d = get(f"{API}/markets?series_ticker={t}&status=settled&limit=1000" + (f"&cursor={cur}" if cur else ""))
            for m in d.get("markets", []):
                rows.append(dict(series=t, family=f, ticker=m["ticker"], event=m["event_ticker"], title=m.get("title"),
                                 sub=m.get("yes_sub_title"), result=m.get("result"), open_time=m.get("open_time"),
                                 close_time=m.get("close_time"), volume=float(m.get("volume_fp") or 0)))
            cur = d.get("cursor")
            if not cur or not d.get("markets"): break
            time.sleep(0.4)
        time.sleep(0.3)
    x = pd.DataFrame(rows); x.to_parquet(ROOT / "data/markets.parquet")
    print(x.groupby("family").agg(markets=("ticker", "size"), events=("event", "nunique"), yes_rate=("result", lambda r: (r == "yes").mean()),
                                  vol=("volume", "sum")).round(3))
    print("close range", x.close_time.min(), x.close_time.max())
main()
