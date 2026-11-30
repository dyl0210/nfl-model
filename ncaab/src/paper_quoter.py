"""LIVE PAPER limit-order quoter for Kalshi men's CBB moneylines. Places NO real orders.

Every INTERVAL seconds:
  1. Pull Pinnacle + Circa moneylines (The Odds API, h2h, regions us+eu = 2 credits) and de-vig (Shin).
  2. Pull Kalshi's open CBB moneyline markets; match each game to the sharp line (both teams).
  3. For each game starting in the next WINDOW_H hours (and > 5 min away), keep virtual orders on the
     first team's market at several cushions:  YES bid = floor(fair - c),  YES offer = ceil(fair + c)
     (selling YES = buying NO). Orders are re-priced every cycle (cancel/replace) as the sharp line moves.
  4. Read Kalshi's public trade tape since the last cycle. A virtual order FILLS only if a trade printed
     strictly through it while it was live (yes_price < bid, or yes_price > offer). One fill per side per
     game per cushion.
Fills -> paper/maker_live_fills.csv (grade later with `python3 src/paper_quoter.py grade`).

  ODDS_API_KEY=... python3 src/paper_quoter.py run 2      # run for 2 hours (~40 credits/hour)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
from sharp_board import imp, shin2  # noqa: E402
from kalshi_vs_sharp import match_team  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
INTERVAL = 180
WINDOW_H = 12
CUSHIONS = [0.01, 0.02, 0.03]
FILLS = ROOT / "paper/maker_live_fills.csv"
LOG = ROOT / "paper/maker_live_log.csv"


def get(url):
    for a in range(6):
        try:
            return json.load(urllib.request.urlopen(url, timeout=30))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(1.5 * (a + 1)); continue
            return {}
        except Exception:
            time.sleep(2)
    return {}


def sharp_fair():
    q = urllib.parse.urlencode(dict(apiKey=os.environ["ODDS_API_KEY"], regions="us,eu", markets="h2h", oddsFormat="american"))
    with urllib.request.urlopen(f"https://api.the-odds-api.com/v4/sports/basketball_ncaab/odds?{q}", timeout=60) as r:
        evs = json.loads(r.read()); rem = r.headers.get("x-requests-remaining")
    out = []
    for ev in evs:
        fairs = {}
        for b in ev["bookmakers"]:
            if b["key"] not in ("pinnacle", "circasports"):
                continue
            for m in b["markets"]:
                if m["key"] != "h2h" or len(m["outcomes"]) != 2:
                    continue
                o1, o2 = m["outcomes"]
                p1 = shin2(imp(o1["price"]), imp(o2["price"]))
                fairs.setdefault(o1["name"], []).append(p1); fairs.setdefault(o2["name"], []).append(1 - p1)
        if fairs:
            out.append(dict(home=ev["home_team"], away=ev["away_team"], commence=pd.Timestamp(ev["commence_time"]),
                            fair={k: float(np.mean(v)) for k, v in fairs.items()},
                            books=len({b["key"] for b in ev["bookmakers"] if b["key"] in ("pinnacle", "circasports")})))
    return out, rem


def kalshi_open():
    ms, cur = [], ""
    for _ in range(10):
        d = get(f"{API}/markets?series_ticker=KXNCAAMBGAME&status=open&limit=1000" + (f"&cursor={cur}" if cur else ""))
        ms += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    ev = {}
    for m in ms:
        ev.setdefault(m["event_ticker"], []).append(m)
    return ev


def run(hours):
    (ROOT / "paper").mkdir(exist_ok=True)
    end = datetime.now(timezone.utc) + timedelta(hours=hours)
    live = {}          # ticker -> dict(cushion -> (bid, offer, fair, since_ts))
    filled = set()     # (ticker, cushion, side)
    if FILLS.exists():
        f0 = pd.read_csv(FILLS)
        filled = set(zip(f0.ticker, f0.cushion, f0.side))
    last_ts = int(time.time())
    while datetime.now(timezone.utc) < end:
        t0 = time.time()
        try:
            sharp, rem = sharp_fair()
        except Exception as e:
            print("sharp pull failed", e, flush=True); time.sleep(INTERVAL); continue
        kev = kalshi_open()
        now = pd.Timestamp.now(tz="UTC")
        # --- 1. check fills on orders that were live during the last interval
        new_fills = []
        for tk, orders in live.items():
            tr = get(f"{API}/markets/trades?ticker={tk}&min_ts={last_ts}&limit=1000").get("trades", [])
            prices = [float(x["yes_price_dollars"]) for x in tr]
            if not prices:
                continue
            lo, hi = min(prices), max(prices)
            for c, (bid, offer, fair, team, commence) in orders.items():
                if (tk, c, "YES") not in filled and lo < bid:
                    filled.add((tk, c, "YES"))
                    new_fills.append(dict(time=now, ticker=tk, team=team, cushion=c, side="YES", price=bid,
                                          cost=bid, fair=fair, edge=fair - bid, commence=commence))
                if (tk, c, "NO") not in filled and hi > offer:
                    filled.add((tk, c, "NO"))
                    new_fills.append(dict(time=now, ticker=tk, team=team, cushion=c, side="NO", price=offer,
                                          cost=1 - offer, fair=1 - fair, edge=(1 - fair) - (1 - offer), commence=commence))
        if new_fills:
            nf = pd.DataFrame(new_fills)
            nf.to_csv(FILLS, mode="a", header=not FILLS.exists(), index=False)
            print(now, "FILLS:", nf[["team", "cushion", "side", "price", "edge"]].to_dict("records"), flush=True)
        last_ts = int(time.time())
        # --- 2. re-price orders from the fresh sharp line
        live = {}
        names = sorted({n for s in sharp for n in (s["home"], s["away"])})
        for evt, mk in kev.items():
            if len(mk) != 2:
                continue
            m = sorted(mk, key=lambda x: x["ticker"])[0]
            other = [x for x in mk if x is not m][0]
            t, o = match_team(m.get("yes_sub_title", ""), names), match_team(other.get("yes_sub_title", ""), names)
            if not t or not o:
                continue
            g = [s for s in sharp if {s["home"], s["away"]} == {t, o}]
            if not g or t not in g[0]["fair"]:
                continue
            g = g[0]
            mins = (g["commence"] - now).total_seconds() / 60
            if not (5 < mins < WINDOW_H * 60):
                continue
            fair = g["fair"][t]
            live[m["ticker"]] = {c: (np.floor((fair - c) * 100) / 100, np.ceil((fair + c) * 100) / 100, fair, t, g["commence"])
                                 for c in CUSHIONS}
        pd.DataFrame([dict(time=now, games_quoted=len(live), credits_left=rem, fills_total=len(filled))]).to_csv(
            LOG, mode="a", header=not LOG.exists(), index=False)
        print(now.strftime("%H:%M"), f"quoting {len(live)} games | fills so far {len(filled)} | credits {rem}", flush=True)
        time.sleep(max(5, INTERVAL - (time.time() - t0)))


def grade():
    f = pd.read_csv(FILLS)
    res = {}
    for tk in f.ticker.unique():
        m = get(f"{API}/markets/{tk}").get("market", {})
        res[tk] = m.get("result")
        time.sleep(0.3)
    f["result"] = f.ticker.map(res)
    f = f[f.result.isin(["yes", "no"])].copy()
    f["won"] = np.where(f.side == "YES", f.result == "yes", f.result == "no").astype(float)
    f["pnl"] = f.won - f.cost
    print(f.groupby("cushion").apply(lambda z: pd.Series({"fills": len(z), "avg_edge_at_fill": z.edge.mean(),
                                                         "win_rate": z.won.mean(), "roi": z.pnl.sum() / z.cost.sum()}),
                                      include_groups=False).round(4))
    f.to_csv(ROOT / "paper/maker_live_graded.csv", index=False)


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(float(sys.argv[2]) if len(sys.argv) > 2 else 2)
    else:
        grade()
