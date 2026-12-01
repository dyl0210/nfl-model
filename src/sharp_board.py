"""Kalshi vs SHARP books board, any sport on The Odds API.

Sharp reference = average no-vig probability from Pinnacle and Circa (whichever post a price at
that exact line). Bookmaker.eu was requested but isn't carried by The Odds API.
No-vig: Shin's method for moneylines (handles favourite-longshot bias), proportional for
spreads/totals (two near-even sides). Kalshi edge = sharp prob - (Kalshi price + taker fee).

  ODDS_API_KEY=... python3 src/sharp_board.py basketball_ncaab        # 12 credits per pull
  ODDS_API_KEY=... python3 src/sharp_board.py americanfootball_nfl
Writes paper/sharp_board_<sport>.csv and appends +EV plays to paper/sharp_plays.csv.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SHARPS = ["pinnacle", "circasports"]
MIN_EDGE = 0.01


def imp(o):
    return 100 / (o + 100) if o > 0 else -o / (-o + 100)


def shin2(p1, p2):
    """Two-way Shin de-vig from raw implied probabilities."""
    b = p1 + p2
    lo, hi = 0.0, 0.4
    row = np.array([p1, p2])
    for _ in range(60):
        z = (lo + hi) / 2
        p = (np.sqrt(z ** 2 + 4 * (1 - z) * row ** 2 / b) - z) / (2 * (1 - z))
        lo, hi = (z, hi) if p.sum() > 1 else (lo, z)
    return p[0] / p.sum()


def pull(sport):
    q = urllib.parse.urlencode(dict(apiKey=os.environ["ODDS_API_KEY"], regions="us,us2,eu,us_ex",
                                    markets="h2h,spreads,totals", oddsFormat="american"))
    with urllib.request.urlopen(f"https://api.the-odds-api.com/v4/sports/{sport}/odds?{q}", timeout=60) as r:
        return json.loads(r.read()), r.headers.get("x-requests-remaining")


def board(events):
    rows = []
    now = datetime.now(timezone.utc)
    for ev in events:
        # skip games that have started: Kalshi prices are then in-game, not comparable to pre-game sharp lines
        if datetime.fromisoformat(ev["commence_time"].replace("Z", "+00:00")) <= now:
            continue
        books = {b["key"]: {m["key"]: m["outcomes"] for m in b["markets"]} for b in ev["bookmakers"]}
        kal = books.get("kalshi")
        if not kal:
            continue
        for mkt, outs in kal.items():
            for o in outs:
                name, point, price = o["name"], o.get("point"), o["price"]
                fair = []
                for s in SHARPS:
                    so = books.get(s, {}).get(mkt)
                    if not so:
                        continue
                    me = [x for x in so if x["name"] == name and x.get("point") == point]
                    if mkt == "h2h":
                        other = [x for x in so if x["name"] != name]
                    elif mkt == "spreads":
                        other = [x for x in so if x["name"] != name and point is not None and x.get("point") == -point]
                    else:
                        other = [x for x in so if x["name"] != name and x.get("point") == point]
                    if not me or not other:
                        continue
                    a, b = imp(me[0]["price"]), imp(other[0]["price"])
                    fair.append(shin2(a, b) if mkt == "h2h" else a / (a + b))
                if not fair:
                    continue
                p = float(np.mean(fair))
                edge, cost_price, fee = probs.kalshi_ev(p, 0.0, price)
                rows.append(dict(game=f"{ev['away_team']} @ {ev['home_team']}",
                                 commence=ev["commence_time"], market=mkt, bet=f"{name} {'' if point is None else point}".strip(),
                                 kalshi_odds=price, kalshi_cents=round(cost_price * 100, 1), fee_cents=round(fee * 100, 2),
                                 sharp_prob=round(p, 4), n_sharps=len(fair), edge_after_fee=round(edge, 4)))
    return pd.DataFrame(rows)


def main(sport):
    events, rem = pull(sport)
    b = board(events)
    if b.empty:
        print("no Kalshi prices with a matching sharp line"); return
    b = b.sort_values("edge_after_fee", ascending=False)
    (ROOT / "paper").mkdir(exist_ok=True)
    b.to_csv(ROOT / f"paper/sharp_board_{sport}.csv", index=False)
    plays = b[b.edge_after_fee >= MIN_EDGE].assign(sport=sport,
                                                    logged_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    log = ROOT / "paper/sharp_plays.csv"
    if len(plays):
        if log.exists():
            old = pd.read_csv(log)
            plays = plays[~(plays.game + plays.bet + plays.market).isin(old.game + old.bet + old.market)]
            plays = pd.concat([old, plays], ignore_index=True)
        plays.to_csv(log, index=False)
    pd.set_option("display.width", 200)
    print(b.head(20).to_string(index=False))
    print(f"\n{(b.edge_after_fee >= MIN_EDGE).sum()} Kalshi prices beat the Pinnacle/Circa fair line by >= {MIN_EDGE:.0%} "
          f"after fees (of {len(b)} compared). Credits left: {rem}")


if __name__ == "__main__":
    main(sys.argv[1])
