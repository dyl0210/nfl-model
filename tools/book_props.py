"""Sportsbook prop consensus -> projections CSVs for src/kalshi_props.py (Kalshi ladder vs the books).

For every NFL game in the next N days, pull player props from The Odds API (US books), de-vig each
book's over/under, take the median line and the median no-vig P(over). Convert (line, P(over)) to a
projected mean with the same distribution family kalshi_props uses, so Kalshi rungs that sit away
from the book line are priced consistently.

  ODDS_API_KEY=... python3 tools/book_props.py [days=3]     -> projections/books_{rush,pass,rec,recs,td}_<date>.csv
  then: python3 src/kalshi_props.py pass projections/books_pass_<date>.csv   (etc.)
Cost: ~1 credit per market per event (5 markets x ~14 games = ~70 credits).
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.the-odds-api.com/v4/sports/americanfootball_nfl"
MK = {"player_pass_yds": "pass", "player_rush_yds": "rush", "player_reception_yds": "rec",
      "player_receptions": "recs", "player_anytime_td": "td", "player_rush_attempts": "ratt"}
# game-to-game spread as a fraction of the mean (normal approx, only used to move from the book line to the mean)
CV = {"pass": 0.29, "rush": 0.55, "rec": 0.65, "recs": 0.45, "ratt": 0.35}


def get(url):
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40)
    return json.load(r), r.headers.get("x-requests-remaining")


def implied(o):
    return 100 / (o + 100) if o > 0 else -o / (-o + 100)


def mean_from(line, p_over, cv):
    """mean m with P(X > line) = p_over for X ~ N(m, cv*m)  (solve by bisection)."""
    lo, hi = max(line * 0.3, 0.1), line * 2.5 + 5
    for _ in range(60):
        m = (lo + hi) / 2
        if 1 - norm.cdf(line, m, cv * m) < p_over:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def main(days=3):
    key = os.environ["ODDS_API_KEY"]
    now = datetime.now(timezone.utc)
    evs, _ = get(f"{API}/events?apiKey={key}")
    evs = [e for e in evs if now < datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00")) < now + timedelta(days=days)]
    ou = defaultdict(list)            # (kind, player) -> [(line, p_over)]
    td = defaultdict(list)            # player -> [p_yes no-vig-ish]
    rem = None
    for e in evs:
        q = urllib.parse.urlencode(dict(apiKey=key, regions="us", oddsFormat="american", markets=",".join(MK)))
        d, rem = get(f"{API}/events/{e['id']}/odds?{q}")
        for b in d.get("bookmakers", []):
            for m in b.get("markets", []):
                kind = MK.get(m["key"])
                if kind == "td":
                    for o in m["outcomes"]:
                        if o["name"] in ("Yes", "Over") or o.get("description"):
                            if o["name"] in ("Yes", "Over"):
                                td[o["description"]].append(implied(o["price"]) / 1.07)   # one-sided market: strip ~7% hold
                    continue
                pairs = defaultdict(dict)
                for o in m["outcomes"]:
                    pairs[(o.get("description"), o.get("point"))][o["name"]] = implied(o["price"])
                for (pl, pt), s in pairs.items():
                    if "Over" in s and "Under" in s and pt is not None:
                        ou[(kind, pl)].append((pt, s["Over"] / (s["Over"] + s["Under"])))
    tag = now.strftime("%Y-%m-%d")
    out = defaultdict(list)
    ratt = {pl: np.median([mean_from(l, p, CV["ratt"]) for l, p in v]) for (k, pl), v in ou.items() if k == "ratt"}
    recs = {pl: np.median([mean_from(l, p, CV["recs"]) for l, p in v]) for (k, pl), v in ou.items() if k == "recs"}
    for (kind, pl), v in ou.items():
        if kind in ("ratt",) or len(v) < 2:
            continue
        line = float(np.median([l for l, _ in v])); p = float(np.median([q for _, q in v]))
        mu = mean_from(line, p, CV[kind])
        row = dict(player=pl, line=line, p_over=round(p, 3), books=len(v))
        if kind == "recs":
            row.update(rec=round(mu, 2), yds=0)
        else:
            row["yds"] = round(mu, 1)
        if kind == "rush":
            row.update(rushes=round(ratt.get(pl, mu / 4.3), 1), pos="QB" if pl in qbs(ou) else "RB")
        if kind == "rec":
            row.update(rec=round(recs.get(pl, mu / 11), 2), pos="WR")
        out[kind].append(row)
    for pl, v in td.items():
        if len(v) >= 2:
            p = float(np.median(v)); out["td"].append(dict(player=pl, td=round(-np.log(1 - min(p, 0.95)), 3), p_yes=round(p, 3), books=len(v), yds=0))
    for kind, rows in out.items():
        f = ROOT / f"projections/books_{kind}_{tag}.csv"
        pd.DataFrame(rows).to_csv(f, index=False); print(f"{kind}: {len(rows)} players -> {f}")
    print(f"{len(evs)} games, credits left {rem}")


def qbs(ou):
    return {pl for (k, pl) in ou if k == "pass"}


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
