"""Timestamps of Trump's Truth Social posts from the public archive trumpstruth.org (100 per page, cursor paging).
Only post times are kept (no text). Polite: 1 request/sec.
  python3 politics/src/truth_history.py [days=400] -> politics/data/truth_times.parquet
"""
import base64
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://www.trumpstruth.org/?sort=desc&per_page=100"


def page(cursor=None):
    url = BASE + (f"&cursor={cursor}" if cursor else "")
    for k in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            h = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "ignore")
            return re.findall(r'time datetime="([^"]+)"', h)
        except Exception:
            time.sleep(5 * (k + 1))
    return []


def main(days=400):
    out, cur = [], None
    stop = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)
    while True:
        ts = page(cur)
        if not ts:
            break
        if out and ts[-1] == out[-1]:
            break                                   # cursor did not advance
        out += ts
        last = pd.Timestamp(ts[-1]).tz_convert("UTC")
        if last < stop or len(ts) < 50:
            break
        c = json.dumps({"status_created_at": last.strftime("%Y-%m-%d %H:%M:%S"), "_pointsToNextItems": True}, separators=(",", ":"))
        cur = base64.b64encode(c.encode()).decode().rstrip("=")
        if len(out) % 2000 < 100:
            print(len(out), last, flush=True)
        time.sleep(1.0)
    s = pd.Series(pd.to_datetime(out, utc=True)).drop_duplicates().sort_values()
    s.to_frame("t").to_parquet(ROOT / "data/truth_times.parquet")
    print("saved", len(s), s.min(), s.max())


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 400)
