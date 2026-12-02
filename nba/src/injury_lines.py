"""Has tonight's NBA injury news been priced into Kalshi's game lines yet?

For every game today: ESPN injury statuses (Out / Doubtful / Questionable / Probable, with the latest note and how
many minutes the player has been playing), Kalshi KXNBAGAME moneyline mids, and Pinnacle's no-vig moneyline
(The Odds API; sharpest book, moves first on news). Flags games where Kalshi differs from Pinnacle by >= GAP.
Kalshi lagging the sharp line right after a status change is the edge; Pinnacle itself is the benchmark.

  ODDS_API_KEY=... python3 nba/src/injury_lines.py            one snapshot -> nba/paper/injury_lines_<ts>.csv
  ODDS_API_KEY=... python3 nba/src/injury_lines.py watch 4    poll every 4 min until the last tip; prints status
                                                              changes and new Kalshi-vs-Pinnacle gaps (~2 credits/poll)
Paper/read-only: never places orders.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src"))
import probs  # noqa: E402

KAPI = "https://api.elections.kalshi.com/trade-api/v2"
UA = {"User-Agent": "Mozilla/5.0"}
GAP = 0.03
K2E = {"GSW": "GS", "NOP": "NO", "NYK": "NY", "SAS": "SA", "UTA": "UTAH", "WAS": "WSH", "BRK": "BKN", "PHO": "PHX"}


def j(url):
    for k in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except Exception:
            time.sleep(2 * (k + 1))
    return {}


def status_of(i):
    c = ((i.get("shortComment") or "") + " " + (i.get("status") or "")).lower()
    for s in ("ruled out", "out", "doubtful", "questionable", "probable", "game-time", "day-to-day"):
        if s in c:
            return {"ruled out": "OUT", "out": "OUT", "game-time": "GTD", "day-to-day": "DTD"}.get(s, s.upper())
    return (i.get("status") or "").upper()


def injuries(today, box):
    d = j("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries")
    name2abbr = dict(zip(today.home_name, today.home)) | dict(zip(today.away_name, today.away))
    rec = box[~box.dnp].sort_values("date").groupby("player").tail(10).groupby("player").agg(
        min=("min", "mean"), pra=("pts", "mean"), gp=("min", "size"), last=("date", "max"))
    rows = []
    for tm in d.get("injuries", []):
        ab = name2abbr.get(tm.get("displayName"))
        if not ab:
            continue
        for i in tm.get("injuries", []):
            nm = i["athlete"]["displayName"]
            r = rec.loc[nm] if nm in rec.index else None
            # short comments sometimes say "questionable" while the status field is "Out"; prefer the comment
            st = status_of({"shortComment": i.get("shortComment"), "status": ""}) or status_of(i)
            rows.append(dict(team=ab, player=nm, status=st, note=(i.get("shortComment") or "")[:110], updated=i.get("date"),
                             min_l10=round(float(r["min"]), 1) if r is not None else 0.0,
                             pts_l10=round(float(r["pra"]), 1) if r is not None else 0.0,
                             played_recently=bool(r is not None and (pd.Timestamp.now(tz="UTC") - r["last"]).days <= 7)))
    return pd.DataFrame(rows)


def kalshi_ml():
    out = {}
    d = j(f"{KAPI}/markets?series_ticker=KXNBAGAME&status=open&limit=1000")
    for m in d.get("markets", []):
        b, a = m.get("yes_bid_dollars"), m.get("yes_ask_dollars")
        if b and a:
            code = m["ticker"].split("-")[-1]
            out[(m["event_ticker"], K2E.get(code, code))] = (float(b), float(a))
    return out


def pinnacle():
    key = os.environ.get("ODDS_API_KEY")
    if not key:
        return {}
    q = urllib.parse.urlencode(dict(apiKey=key, regions="eu", markets="h2h", bookmakers="pinnacle", oddsFormat="american"))
    try:
        with urllib.request.urlopen(f"https://api.the-odds-api.com/v4/sports/basketball_nba/odds?{q}", timeout=30) as r:
            ev = json.load(r); rem = r.headers.get("x-requests-remaining")
    except Exception as e:
        print("odds api error", type(e).__name__); return {}
    imp = lambda o: 100 / (o + 100) if o > 0 else -o / (-o + 100)
    out = {}
    for e in ev:
        for bk in e.get("bookmakers", []):
            for mk in bk["markets"]:
                o = {x["name"]: x["price"] for x in mk["outcomes"]}
                if e["home_team"] in o and e["away_team"] in o:
                    ph, pa = imp(o[e["home_team"]]), imp(o[e["away_team"]])
                    out[(e["home_team"], e["away_team"])] = (ph / (ph + pa), bk.get("last_update"))
    out["_remaining"] = rem
    return out


def snapshot(quiet=False):
    sched = pd.read_parquet(ROOT / "data/schedule.parquet")
    box = pd.read_parquet(ROOT / "data/box.parquet")
    now = pd.Timestamp.now(tz="UTC")
    today = sched[sched.hs.isna() & (sched.date > now - pd.Timedelta(minutes=10)) & (sched.date < now + pd.Timedelta(hours=14))]
    inj = injuries(today, box)
    ml = kalshi_ml(); pin = pinnacle()
    rows = []
    for g in today.itertuples():
        kh = [v for (e, t), v in ml.items() if t == g.home and (g.away in e or K2E.get(g.away, g.away) in e or
                                                               any(k for k, v2 in K2E.items() if v2 == g.away and k in e))]
        ph_pin = pin.get((g.home_name, g.away_name), (np.nan, None))
        bid, ask = kh[0] if kh else (np.nan, np.nan)
        kmid = (bid + ask) / 2
        key_inj = inj[(inj.team.isin([g.home, g.away])) & (inj.min_l10 >= 20) & inj.status.isin(["OUT", "DOUBTFUL", "QUESTIONABLE", "GTD", "DTD"])]
        rows.append(dict(tip_et=g.date.tz_convert("America/New_York").strftime("%I:%M %p"), game=f"{g.away}@{g.home}",
                         kalshi_home=round(kmid, 3), kalshi_bid_ask=f"{bid:.2f}/{ask:.2f}", pinnacle_home=round(ph_pin[0], 3),
                         gap=round(ph_pin[0] - kmid, 3) if ph_pin[0] == ph_pin[0] else np.nan,
                         key_injuries="; ".join(f"{r.team} {r.player} {r.status} ({r.min_l10:.0f}m)" for r in key_inj.itertuples())))
    d = pd.DataFrame(rows)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    (ROOT / "paper").mkdir(exist_ok=True)
    d.to_csv(ROOT / f"paper/injury_lines_{ts}.csv", index=False)
    inj.to_csv(ROOT / f"paper/injuries_{ts}.csv", index=False)
    if not quiet:
        pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 120)
        print(d.to_string(index=False)); print("odds api credits remaining:", pin.get("_remaining"))
        q = inj[inj.status.isin(["QUESTIONABLE", "DOUBTFUL", "GTD", "DTD"]) & (inj.min_l10 >= 15)]
        print("\nUNDECIDED rotation players (status can flip before tip):")
        print(q[["team", "player", "status", "min_l10", "pts_l10", "note"]].to_string(index=False))
    return d, inj


def watch(minutes=4):
    prev_st, prev_gap = {}, {}
    while True:
        d, inj = snapshot(quiet=True)
        if d.empty:
            print("no games left"); return
        now = datetime.now(timezone.utc).strftime("%H:%M")
        for r in inj.itertuples():
            k = (r.team, r.player)
            if k in prev_st and prev_st[k] != r.status and r.min_l10 >= 15:
                print(f"{now} STATUS {r.team} {r.player}: {prev_st[k]} -> {r.status} ({r.min_l10}m) | {r.note}", flush=True)
            prev_st[k] = r.status
        for r in d.itertuples():
            if r.gap == r.gap and abs(r.gap) >= GAP and abs(prev_gap.get(r.game, 0)) < GAP:
                side = "HOME" if r.gap > 0 else "AWAY"
                print(f"{now} GAP {r.game}: Kalshi {r.kalshi_bid_ask} vs Pinnacle home {r.pinnacle_home:.3f} -> Kalshi cheap on {side} "
                      f"({r.gap:+.3f}) | {r.key_injuries}", flush=True)
            prev_gap[r.game] = r.gap if r.gap == r.gap else 0
        time.sleep(60 * minutes)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "watch":
        watch(float(sys.argv[2]) if len(sys.argv) > 2 else 4)
    else:
        snapshot()
