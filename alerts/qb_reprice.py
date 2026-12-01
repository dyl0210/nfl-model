"""QB-injury repricer: when a starting QB goes down, re-simulate that team's season with a backup downgrade and compare
to Kalshi's win-total ladder before it catches up (season ladders lag game lines by hours).

  python3 alerts/qb_reprice.py Saints            # manual
  (also called automatically by news_alerts.py on QB-out headlines)
Downgrades tested: -2 / -3 / -4.5 points per game; an edge is only reported if it holds at -2 (conservative).
"""
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "futures")); sys.path.insert(0, str(ROOT / "src"))
import probs  # noqa: E402
import win_totals as wt  # noqa: E402

NICK = {"Cardinals": "ARI", "Falcons": "ATL", "Ravens": "BAL", "Bills": "BUF", "Panthers": "CAR", "Bears": "CHI",
        "Bengals": "CIN", "Browns": "CLE", "Cowboys": "DAL", "Broncos": "DEN", "Lions": "DET", "Packers": "GB",
        "Texans": "HOU", "Colts": "IND", "Jaguars": "JAX", "Chiefs": "KC", "Raiders": "LV", "Chargers": "LAC",
        "Rams": "LA", "Dolphins": "MIA", "Vikings": "MIN", "Patriots": "NE", "Saints": "NO", "Giants": "NYG",
        "Jets": "NYJ", "Eagles": "PHI", "Steelers": "PIT", "49ers": "SF", "Seahawks": "SEA", "Buccaneers": "TB",
        "Titans": "TEN", "Commanders": "WAS"}
KCODE = {"LA": "LAR", "JAX": "JAC"}
API = "https://api.elections.kalshi.com/trade-api/v2"
GAMES = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"


def reprice(team, min_edge=0.08):
    s = pd.read_csv(GAMES, low_memory=False)
    s = s[(s.season == s.season.max()) & (s.game_type == "REG")].copy()
    an = wt.kalshi_games(s)
    kick = pd.to_datetime(s.gameday + " " + s.gametime.fillna("13:00")).dt.tz_localize("America/New_York")
    started = set(s.game_id[kick <= pd.Timestamp.now(tz="UTC")])
    r, hfa, _ = wt.ratings(s, {k: v for k, v in an.items() if k not in started})
    done = s[s.result.notna()]
    wins = int(((done.home_team == team) & (done.result > 0)).sum() + ((done.away_team == team) & (done.result < 0)).sum())
    rem = s[s.result.isna() & ((s.home_team == team) | (s.away_team == team))]
    rng = np.random.default_rng(0)
    N = 50000
    dist = {}
    for delta in (-2.0, -3.0, -4.5):
        W = np.full(N, wins, float)
        for x in rem.itertuples():
            home = x.home_team == team
            opp = x.away_team if home else x.home_team
            sp = 13.5 * norm.ppf(an[x.game_id]) * (1 if home else -1) if x.game_id in an else \
                (hfa if home else -hfa) + r[team] - r[opp]
            W += rng.random(N) < norm.cdf((sp + delta + rng.normal(0, 2.0, N)) / 13.5)
        dist[delta] = W
    code = KCODE.get(team, team)
    ms = json.load(urllib.request.urlopen(f"{API}/markets?event_ticker=KXNFLWINS-27{code}&limit=100", timeout=30)).get("markets", [])
    out = []
    for m in ms:
        n = int(m["ticker"].split("-")[-1])
        b, a = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
        ps = {d: float((w >= n).mean()) for d, w in dist.items()}
        en = {d: (1 - p) - (1 - b) - float(probs.kalshi_fee(1 - b)) for d, p in ps.items()} if 0 < b < 1 else {}
        ey = {d: p - a - float(probs.kalshi_fee(a)) for d, p in ps.items()} if 0 < a < 1 else {}
        for side, e, price in (("NO", en, 1 - b), ("YES", ey, a)):
            if e and min(e.values()) >= min_edge:          # must hold across all downgrade assumptions
                out.append(f"{team} {n}+ wins: Kalshi {b:.2f}/{a:.2f}; fair YES {ps[-3.0]:.0%} (range {ps[-2.0]:.0%}-{ps[-4.5]:.0%}). "
                           f"{side} @ {price:.2f}, edge {min(e.values()):+.0%} to {max(e.values()):+.0%}")
    return out, wins, len(rem)


if __name__ == "__main__":
    t = sys.argv[1]
    team = NICK.get(t, t)
    out, w, left = reprice(team)
    print(f"{team}: {w} wins, {left} left")
    print("\n".join(out) if out else "no rung off by 8%+ under every backup downgrade")
