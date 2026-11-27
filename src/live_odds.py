"""Live NFL spreads + totals from The Odds API (works on the free plan).

Cost: 9 credits per pull (3 regions x 3 markets; us_ex = exchanges incl. Kalshi, eu incl. Pinnacle).
Set BOOKS=kalshi to price and take bets only at Kalshi. Each pull is saved to
data/live_odds/<timestamp>.csv, so over a season this builds our own record of
early-week lines from many books.

  ODDS_API_KEY=... python3 src/live_odds.py      # pull + save, print summary

`lines(df)` returns, per game_id: consensus (median) spread/total in nflverse sign
convention plus the best number and book for each side (line shopping).
The key is read from the environment only — never stored in the repo.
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
from odds_history import NAMES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/live_odds"
URL = "https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds"


def pull():
    q = urllib.parse.urlencode(dict(apiKey=os.environ["ODDS_API_KEY"], regions="us,us_ex,eu",
                                    markets="h2h,spreads,totals", oddsFormat="american"))
    with urllib.request.urlopen(f"{URL}?{q}", timeout=60) as r:
        data = json.loads(r.read()); rem = r.headers.get("x-requests-remaining")
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    rows = []
    for ev in data:
        h, a = NAMES.get(ev["home_team"]), NAMES.get(ev["away_team"])
        for bk in ev.get("bookmakers", []):
            for mk in bk.get("markets", []):
                for o in mk["outcomes"]:
                    rows.append(dict(pulled_at=ts, commence=ev["commence_time"], home=h, away=a,
                                     book=bk["key"], market=mk["key"], name=o["name"],
                                     point=o.get("point"), price=o.get("price"),
                                     side=("home" if o["name"] == ev["home_team"] else
                                           "away" if o["name"] == ev["away_team"] else o["name"].lower())))
    df = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"{ts}.csv", index=False)
    return df, rem


def lines(df, games, books=None):
    """Summarise one pull per game in nflverse conventions (+spread = home favoured).
    books: optional list of book keys (e.g. ["kalshi"]) to restrict to."""
    books = books or [b for b in os.environ.get("BOOKS", "").split(",") if b]
    if books:
        df = df[df.book.isin(books)]
    g = games[games.result.isna()][["game_id", "home_team", "away_team"]]
    out = []
    for (h, a), x in df.groupby(["home", "away"]):
        m = g[(g.home_team == h) & (g.away_team == a)]
        if m.empty:
            continue
        r = dict(game_id=m.game_id.iloc[0], pulled_at=x.pulled_at.iloc[0])
        sp = x[x.market == "spreads"]
        hs, as_ = sp[sp.side == "home"], sp[sp.side == "away"]
        if len(hs):
            r["spread"] = -float(np.median(hs.point))
            # best for a home bettor = most points (largest odds-api point), tie-break on price
            b = hs.sort_values(["point", "price"], ascending=False).iloc[0]
            r.update(best_home_line=-b.point, best_home_price=b.price, best_home_book=b.book)
            b = as_.sort_values(["point", "price"], ascending=False).iloc[0]
            r.update(best_away_line=b.point, best_away_price=b.price, best_away_book=b.book)
        to = x[x.market == "totals"]
        ov, un = to[to.side == "over"], to[to.side == "under"]
        if len(ov):
            r["total"] = float(np.median(ov.point))
            b = ov.sort_values(["point", "price"], ascending=[True, False]).iloc[0]
            r.update(best_over_line=b.point, best_over_price=b.price, best_over_book=b.book)
            b = un.sort_values(["point", "price"], ascending=False).iloc[0]
            r.update(best_under_line=b.point, best_under_price=b.price, best_under_book=b.book)
        ml = x[x.market == "h2h"]
        if len(ml):
            r["home_ml"] = ml[ml.side == "home"].price.max()
            r["away_ml"] = ml[ml.side == "away"].price.max()
        r["n_books"] = x.book.nunique()
        out.append(r)
    return pd.DataFrame(out)


def latest():
    f = sorted(OUT.glob("*.csv"))
    return pd.read_csv(f[-1]) if f else None


if __name__ == "__main__":
    df, rem = pull()
    s = lines(df, pd.read_csv(ROOT / "data/games.csv"))
    print(s.to_string(index=False))
    print(f"\n{len(s)} games, {df.book.nunique()} books; credits left: {rem}")
