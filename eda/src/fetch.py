"""Settled Kalshi basketball markets + a leak-safe PRE-GAME quote for each (EDA data).

For each series: list every settled market (result, strike, volume), then one event-level hourly
candlestick call per game (all markets in the event at once). Quote = last hourly candle that ENDS
before the cutoff:
  NBA:  cutoff = ESPN tip time - 30 min (nba/data/schedule.parquet), fallback close_time - 3.5h
  CBB:  cutoff = close_time - 3h   (close ~30 min after the final horn; validated earlier in ncaab/)
  NFL:  cutoff = kickoff - 30 min (nflverse schedule; fallback close - 4h)
  NHL:  cutoff = close_time - 3.5h (props/lines close at the final horn)
  Weather (KXHIGH*/KXLOW*): cutoff = 22:00 UTC on the day before the measured date
Raw event candles cached in eda/data/raw/<series>/<event>.json.
  python3 eda/src/fetch.py KXNBAPTS KXNBAREB ...     -> eda/data/<series>.parquet
"""
import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.elections.kalshi.com/trade-api/v2"
K2E = {"GSW": "GS", "NOP": "NO", "NYK": "NY", "SAS": "SA", "UTA": "UTAH", "WAS": "WSH"}


def get(url):
    for a in range(8):
        try:
            return json.load(urllib.request.urlopen(url, timeout=40))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(1.5 * (a + 1)); continue
            if e.code == 404:
                return {}
            time.sleep(2)
        except Exception:
            time.sleep(2)
    return {}


def ts(s):
    return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def settled(series):
    out, cur = [], ""
    while True:
        d = get(f"{API}/markets?series_ticker={series}&status=settled&limit=1000" + (f"&cursor={cur}" if cur else ""))
        out += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
        time.sleep(0.2)
    return out


def nba_tips():
    f = ROOT.parent / "nba/data/schedule.parquet"
    if not f.exists():
        return {}
    s = pd.read_parquet(f)
    s["d"] = s.date.dt.tz_convert("America/New_York").dt.strftime("%y%b%d").str.upper()
    return {(r.d, r.away, r.home): int(r.date.timestamp()) for r in s.itertuples()}


def nfl_kicks():
    """{(date 'yyMONdd', 'AWYHOME' kalshi code string) -> kickoff ts} from nflverse schedule (ET)."""
    f = Path("/tmp/nflverse_games.csv")
    if not f.exists():
        return {}
    g = pd.read_csv(f, low_memory=False)
    g = g[g.season >= 2025].dropna(subset=["gametime"])
    k = {}
    code = {"LA": "LAR", "JAX": "JAC"}
    for r in g.itertuples():
        kt = pd.Timestamp(f"{r.gameday} {r.gametime}").tz_localize("America/New_York")
        day = kt.strftime("%y%b%d").upper()
        for a, h in ((r.away_team, r.home_team), (code.get(r.away_team, r.away_team), code.get(r.home_team, r.home_team))):
            k[(day, a + h)] = int(kt.timestamp())
    return k


def main(series_list):
    tips = nba_tips()
    kicks = nfl_kicks()
    for series in series_list:
        raw = ROOT / "data/raw" / series
        raw.mkdir(parents=True, exist_ok=True)
        ms = settled(series)
        print(series, len(ms), "settled markets", flush=True)
        if not ms:
            continue
        by_ev = {}
        for m in ms:
            by_ev.setdefault(m["event_ticker"], []).append(m)
        rows = []
        for i, (ev, mm) in enumerate(by_ev.items()):
            close = max(ts(m["close_time"]) for m in mm)
            cut = close - int(3 * 3600)
            if series.startswith(("KXHIGH", "KXLOW", "KXRAIN")):
                # weather: quote at 22:00 UTC the day BEFORE the measured day (5 PM ET; no observations yet)
                d = dt.datetime.strptime(ev.split("-")[1], "%y%b%d").replace(tzinfo=dt.timezone.utc)
                cut = int((d - dt.timedelta(hours=2)).timestamp())
            elif series.startswith("KXNFL"):
                # NFL props/lines close at the final whistle (~3h after kickoff): use kickoff - 30 min
                code = ev.split("-")[1]
                cut = kicks.get((code[:7], code[7:]), None)
                cut = cut - 1800 if cut else close - 4 * 3600
            elif series.startswith("KXNCAAF"):
                cut = close - int(4.5 * 3600)          # CFB games run ~3h20-3h45; market closes at the final whistle
            elif series.startswith("KXUFC"):
                cut = close - 8 * 3600                 # fight closes when it ends; 8h back = before the card starts
            elif series.startswith("KXF1"):
                cut = close - 4 * 3600
            elif series.startswith(("KXEPL", "KXUCL", "KXUEL", "KXLALIGA", "KXSERIEA", "KXBUNDESLIGA", "KXLIGUE1", "KXMLS", "KXEFL")):
                cut = close - 3 * 3600                 # ~1h before kickoff (90 min + stoppage + half-time ~ 1h55)
            elif series.startswith("KXNHL"):
                # NHL markets close at the final horn (~2h50m after puck drop): close - 3.5h is always pre-game
                cut = close - int(3.5 * 3600)
            elif series.startswith("KXNBA"):
                cut = close - int(3.5 * 3600)
                code = ev.split("-")[1]            # 26NOV30NOPSAC
                day, teams = code[:7], code[7:]
                for k in range(2, 5):
                    a, h = K2E.get(teams[:k], teams[:k]), K2E.get(teams[k:], teams[k:])
                    if (day, a, h) in tips:
                        cut = tips[(day, a, h)] - 1800; break
            f = raw / f"{ev}.json"
            if f.exists():
                c = json.loads(f.read_text())
            else:
                c = get(f"{API}/series/{series}/events/{ev}/candlesticks?start_ts={cut - 3 * 86400}&end_ts={cut}&period_interval=60")
                f.write_text(json.dumps(c)); time.sleep(0.15)
            q = {}
            for tk, cs in zip(c.get("market_tickers", []), c.get("market_candlesticks", [])):
                cs = [x for x in cs if x["end_period_ts"] <= cut]
                if cs:
                    x = cs[-1]
                    b, a = x.get("yes_bid", {}).get("close_dollars"), x.get("yes_ask", {}).get("close_dollars")
                    vol = sum(float(y.get("volume_fp") or 0) for y in cs)
                    q[tk] = (float(b) if b else np.nan, float(a) if a else np.nan, vol)
            for m in mm:
                b, a, v = q.get(m["ticker"], (np.nan, np.nan, 0.0))
                rows.append(dict(series=series, event=ev, ticker=m["ticker"], sub=m.get("yes_sub_title"),
                                 floor=m.get("floor_strike"), cap=m.get("cap_strike"), strike_type=m.get("strike_type"),
                                 rules=(m.get("rules_primary") or "")[:200],
                                 title=m.get("title"), strike=m.get("floor_strike"), result=m.get("result"),
                                 volume=float(m.get("volume_fp") or 0), pre_volume=v, bid=b, ask=a,
                                 cutoff=cut, close=ts(m["close_time"])))
            if i % 200 == 0:
                print(f"  {series} {i}/{len(by_ev)} events", flush=True)
        pd.DataFrame(rows).to_parquet(ROOT / f"data/{series}.parquet")
        print(series, "saved", len(rows), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
