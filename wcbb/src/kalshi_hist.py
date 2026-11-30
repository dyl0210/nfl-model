"""Kalshi women's college basketball settled markets + leak-safe pre-game prices (public API).

Price = last hourly candle ending at or before min(listed start, close - 3h). Kalshi's listed
start time can't be trusted (tennis: 42% listed after close), and a college game lasts ~2h, so a
candle >= 3h before the market closed is pre-tip.

  python3 src/kalshi_hist.py game                # moneyline markets (one side per game)
  python3 src/kalshi_hist.py lines               # spread/total: only the strike nearest the sharp line
Output: data/kalshi_<kind>.parquet. Candles cached in data/kalshi_raw/.
"""
import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.elections.kalshi.com/trade-api/v2"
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
    for _ in range(60):
        d = get(f"{API}/markets?series_ticker={series}&status=settled&limit=1000" + (f"&cursor={cur}" if cur else ""))
        ms = d.get("markets", []); out += ms; cur = d.get("cursor")
        if not cur or not ms:
            break
        time.sleep(0.5)
    return out


def price(series, m):
    occ = m.get("occurrence_datetime") or m.get("expected_expiration_time")
    if not occ:
        return None
    f = RAW / f"{m['ticker']}.json"
    close_ts = int(dt.datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")).timestamp())
    occ_ts = int(dt.datetime.fromisoformat(occ.replace("Z", "+00:00")).timestamp())
    cutoff = min(occ_ts, close_ts - 3 * 3600)
    if f.exists():
        c = json.loads(f.read_text())
    else:
        c = get(f"{API}/series/{series}/markets/{m['ticker']}/candlesticks?start_ts={cutoff - 36 * 3600}"
                f"&end_ts={cutoff}&period_interval=60")
        RAW.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(c))
        time.sleep(0.3)
    cs = [x for x in c.get("candlesticks", []) if x.get("yes_ask", {}).get("close_dollars") and x["end_period_ts"] <= cutoff]
    if not cs:
        return None
    last = cs[-1]
    return dict(ticker=m["ticker"], event=m["event_ticker"], title=m.get("title"), yes_sub=m.get("yes_sub_title"),
                strike=m.get("floor_strike"), result=m.get("result"), close_time=m["close_time"], occurrence=occ,
                candle_end=pd.Timestamp(last["end_period_ts"], unit="s", tz="UTC"),
                yes_ask=float(last["yes_ask"]["close_dollars"]), yes_bid=float(last["yes_bid"]["close_dollars"] or 0),
                vol=float(last.get("volume_fp") or 0))


def main(kind):
    if kind == "game":
        ms = markets("KXNCAAWBGAME")
        print("game markets", len(ms), flush=True)
        seen, rows = set(), []
        for m in ms:
            if m["event_ticker"] in seen:
                continue
            r = price("KXNCAAWBGAME", m)
            if r:
                rows.append(r); seen.add(m["event_ticker"])
            if len(rows) % 200 == 0 and r:
                print(len(rows), flush=True)
        pd.DataFrame(rows).to_parquet(ROOT / "data/kalshi_game.parquet")
        print("saved", len(rows))


def lines():
    """Spread/total strikes near the sharp line for games already matched in the moneyline backtest."""
    import numpy as np
    rows_game = pd.read_parquet(ROOT / "data/kalshi_vs_sharp_rows.parquet")
    codes = {e.split("-", 1)[1] for e in rows_game.event}          # e.g. 26NOV28LOUCREI
    sh = pd.read_parquet(ROOT / "data/sharp_lines.parquet")
    out = []
    for series, kind, width in (("KXNCAAMBSPREAD", "spread", 6), ("KXNCAAMBTOTAL", "total", 9)):
        ms = [m for m in markets(series) if m["event_ticker"].split("-", 1)[1] in codes]
        print(series, len(ms), "markets for matched games", flush=True)
        # crude centre per event from the strikes Kalshi listed (they centre ladders on the market line)
        by_ev = {}
        for m in ms:
            by_ev.setdefault(m["event_ticker"], []).append(m)
        for ev, group in by_ev.items():
            ks = sorted(g.get("floor_strike") or 0 for g in group)
            centre = np.median(ks)
            for m in group:
                if abs((m.get("floor_strike") or 0) - centre) > width:
                    continue
                r = price(series, m)
                if r:
                    r["kind"] = kind
                    out.append(r)
        print(series, "priced", sum(1 for r in out if r["kind"] == kind), flush=True)
    pd.DataFrame(out).to_parquet(ROOT / "data/kalshi_lines.parquet")
    print("saved", len(out))


def secondary():
    """First-half spread/total and full-game team totals for games matched in the moneyline backtest."""
    import numpy as np
    rows_game = pd.read_parquet(ROOT / "data/kalshi_vs_sharp_rows.parquet")
    codes = {e.split("-", 1)[1] for e in rows_game.event}
    out = []
    for series, kind, width in (("KXNCAAMB1HTOTAL", "h1_total", 5), ("KXNCAAMB1HSPREAD", "h1_spread", 4),
                                ("KXNCAAMBTEAMTOTAL", "team_total", 5)):
        ms = [m for m in markets(series) if m["event_ticker"].split("-", 1)[1] in codes]
        print(series, len(ms), "markets for matched games", flush=True)
        by_ev = {}
        for m in ms:
            # team totals: one ladder per team -> group by event + team code suffix
            key = m["event_ticker"] + ("|" + m["ticker"].rsplit("-", 1)[1].rstrip("0123456789") if kind == "team_total" else "")
            by_ev.setdefault(key, []).append(m)
        for ev, group in by_ev.items():
            centre = np.median([g.get("floor_strike") or 0 for g in group])
            for m in group:
                if abs((m.get("floor_strike") or 0) - centre) > width:
                    continue
                r = price(series, m)
                if r:
                    r["kind"] = kind
                    out.append(r)
        print(series, "priced", sum(1 for r in out if r["kind"] == kind), flush=True)
        pd.DataFrame(out).to_parquet(ROOT / "data/kalshi_secondary.parquet")
    print("saved", len(out))


if __name__ == "__main__":
    if sys.argv[1] == "secondary":
        secondary(); sys.exit()
    if sys.argv[1] == "lines":
        lines(); sys.exit()
    main(sys.argv[1])
