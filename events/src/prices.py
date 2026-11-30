"""Daily price history for every settled event-market outcome (Kalshi public candlesticks, period 1 day).
Cached per market in data/raw/. Output: data/daily.parquet (ticker, day_end, yes_bid, yes_ask, last, volume)."""
import datetime as dt
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.elections.kalshi.com/trade-api/v2"
RAW = ROOT / "data/raw"


def get(url):
    for a in range(8):
        try:
            return json.load(urllib.request.urlopen(url, timeout=30))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(1.5 * (a + 1)); continue
            return {}
        except Exception:
            time.sleep(2)
    return {}


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    m = pd.read_parquet(ROOT / "data/markets.parquet")
    rows = []
    for i, r in enumerate(m.itertuples()):
        f = RAW / f"{r.ticker}.json"
        if f.exists():
            c = json.loads(f.read_text())
        else:
            close = int(dt.datetime.fromisoformat(r.close_time.replace("Z", "+00:00")).timestamp())
            start = max(close - 120 * 86400, int(dt.datetime.fromisoformat((r.open_time or r.close_time).replace("Z", "+00:00")).timestamp()))
            c = get(f"{API}/series/{r.series}/markets/{r.ticker}/candlesticks?start_ts={start}&end_ts={close}&period_interval=1440")
            f.write_text(json.dumps(c)); time.sleep(0.3)
        for x in c.get("candlesticks", []):
            ya, yb = x.get("yes_ask", {}).get("close_dollars"), x.get("yes_bid", {}).get("close_dollars")
            rows.append(dict(ticker=r.ticker, day_end=x["end_period_ts"], yes_ask=float(ya) if ya else None,
                             yes_bid=float(yb) if yb else None,
                             last=float(x["price"]["close_dollars"]) if x.get("price", {}).get("close_dollars") else None,
                             volume=float(x.get("volume_fp") or 0)))
        if i % 300 == 0:
            print(i, len(rows), flush=True)
    pd.DataFrame(rows).to_parquet(ROOT / "data/daily.parquet")
    print("saved", len(rows))


if __name__ == "__main__":
    main()
