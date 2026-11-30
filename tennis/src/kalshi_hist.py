"""Fetch Kalshi's settled tennis match markets + their pre-match prices (public API, no login).

For each settled match market we take the hourly candle that ends at or before the scheduled
start (occurrence_datetime): yes ask, yes bid, last trade. That is a price you could actually
have bought before the match. Cached per market in data/kalshi_raw/ (safe to re-run/resume).

  python3 src/kalshi_hist.py      # -> data/kalshi_tennis.parquet
"""
import datetime as dt
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = ["KXATPMATCH", "KXWTAMATCH", "KXATPCHALLENGERMATCH", "KXWTACHALLENGERMATCH"]
RAW = ROOT / "data/kalshi_raw"


def get(url):
    for a in range(8):
        try:
            return json.load(urllib.request.urlopen(url, timeout=30))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(1.5 * (a + 1)); continue
            if e.code == 404:
                return {}
            raise
        except Exception:
            time.sleep(2)
    return {}


def markets(series):
    out, cur = [], ""
    for _ in range(50):
        d = get(f"{API}/markets?series_ticker={series}&status=settled&limit=1000" + (f"&cursor={cur}" if cur else ""))
        ms = d.get("markets", []); out += ms; cur = d.get("cursor")
        if not cur or not ms:
            break
        time.sleep(0.5)
    return out


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    rows = []
    for s in SERIES:
        ms = markets(s)
        print(s, len(ms), flush=True)
        seen_events = set()
        for m in ms:
            # one side per event is enough (the other side is its complement); keep both if cheap
            occ = m.get("occurrence_datetime") or m.get("expected_expiration_time")
            if not occ:
                continue
            f = RAW / f"{m['ticker']}.json"
            if f.exists():
                c = json.loads(f.read_text())
            else:
                if m["event_ticker"] in seen_events:
                    continue          # skip second side to halve requests
                start = dt.datetime.fromisoformat(occ.replace("Z", "+00:00"))
                end_ts = int(start.timestamp()); beg = end_ts - 36 * 3600
                c = get(f"{API}/series/{s}/markets/{m['ticker']}/candlesticks?start_ts={beg}&end_ts={end_ts}&period_interval=60")
                f.write_text(json.dumps(c))
                time.sleep(0.35)
            seen_events.add(m["event_ticker"])
            # Kalshi's occurrence_datetime is NOT reliable (42% of ATP markets list a start AFTER the market
            # closed), so in-play/finished prices leaked in. Cutoff = min(listed start, close - 4h): almost no
            # tennis match lasts > 4h, so a candle ending before close-4h is pre-match.
            close_ts = int(dt.datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")).timestamp())
            occ_ts = int(dt.datetime.fromisoformat(occ.replace("Z", "+00:00")).timestamp())
            cutoff = min(occ_ts, close_ts - 4 * 3600)
            cs = [x for x in c.get("candlesticks", []) if x.get("yes_ask", {}).get("close_dollars")
                  and x["end_period_ts"] <= cutoff]
            if not cs:
                continue
            last = cs[-1]
            ask = float(last["yes_ask"]["close_dollars"]); bid = float(last["yes_bid"]["close_dollars"] or 0)
            rows.append(dict(close_time=m["close_time"], hours_before_close=(close_ts - last["end_period_ts"]) / 3600,
                             series=s, ticker=m["ticker"], event=m["event_ticker"], title=m.get("title"),
                             event_title=None, occurrence=occ, result=m.get("result"), yes_ask=ask, yes_bid=bid,
                             last_trade=float(last["price"]["close_dollars"]) if last.get("price", {}).get("close_dollars") else None,
                             candle_end=last["end_period_ts"], vol=float(last.get("volume_fp") or 0),
                             oi=float(last.get("open_interest_fp") or 0)))
        print(s, "done, rows so far", len(rows), flush=True)
    pd.DataFrame(rows).to_parquet(ROOT / "data/kalshi_tennis.parquet")
    print("saved", len(rows))


if __name__ == "__main__":
    main()
