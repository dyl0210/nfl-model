"""Extra pre-game features per (game, team) for the NHL model. All use information available before puck drop
(lineups and starting goalies are confirmed pre-game; everything else is from earlier games).

  travel_km      great-circle distance from the previous game's arena to this one
  tz_shift       hours of time-zone change since the previous game (positive = travelled east)
  g4, g7         games played in the previous 4 / 7 days (schedule density)
  gk_starts7     starts by tonight's starting goalie in the previous 7 days
  missing_xg     share of the team's recent individual shot-creation (EW xG/game of each skater) missing tonight:
                 skaters who played >= 5 of the team's last 10 games but are not in tonight's lineup
  close_ev_xgf / close_ev_xga  even-strength xG in close-score situations only (|score diff| <= 1), per game
"""
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARENA = {  # lat, lon, utc offset (standard time)
    "ANA": (33.81, -117.88, -8), "BOS": (42.37, -71.06, -5), "BUF": (42.88, -78.88, -5), "CGY": (51.04, -114.05, -7),
    "CAR": (35.80, -78.72, -5), "CHI": (41.88, -87.67, -6), "COL": (39.75, -105.01, -7), "CBJ": (39.97, -83.01, -5),
    "DAL": (32.79, -96.81, -6), "DET": (42.34, -83.06, -5), "EDM": (53.55, -113.50, -7), "FLA": (26.16, -80.33, -5),
    "LAK": (34.04, -118.27, -8), "MIN": (44.94, -93.10, -6), "MTL": (45.50, -73.57, -5), "NSH": (36.16, -86.78, -6),
    "NJD": (40.73, -74.17, -5), "NYI": (40.72, -73.59, -5), "NYR": (40.75, -73.99, -5), "OTT": (45.30, -75.93, -5),
    "PHI": (39.90, -75.17, -5), "PIT": (40.44, -79.99, -5), "SJS": (37.33, -121.90, -8), "SEA": (47.62, -122.35, -8),
    "STL": (38.63, -90.20, -6), "TBL": (27.94, -82.45, -5), "TOR": (43.64, -79.38, -5), "UTA": (40.77, -111.90, -7),
    "VAN": (49.28, -123.11, -8), "VGK": (36.10, -115.18, -8), "WSH": (38.90, -77.02, -5), "WPG": (49.89, -97.14, -6),
    "ARI": (33.53, -112.26, -7),
}


def hav(a, b):
    (la1, lo1, _), (la2, lo2, _) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def schedule_feats(games):
    rows = []
    for g in games.itertuples():
        for team, home in ((g.home, 1), (g.away, 0)):
            rows.append(dict(game=g.game, date=pd.Timestamp(g.date), team=team, venue=g.home,
                             goalie=g.home_goalie if home else g.away_goalie))
    d = pd.DataFrame(rows).sort_values(["date", "game"]).reset_index(drop=True)
    out = []
    for team, z in d.groupby("team"):
        z = z.reset_index(drop=True)
        for i, r in z.iterrows():
            prev = z.iloc[i - 1] if i else None
            km = hav(ARENA.get(prev.venue, ARENA["CHI"]), ARENA.get(r.venue, ARENA["CHI"])) if prev is not None else 0.0
            tz = (ARENA.get(r.venue, ARENA["CHI"])[2] - ARENA.get(prev.venue, ARENA["CHI"])[2]) if prev is not None else 0
            past = z[(z.date < r.date)]
            out.append(dict(game=r.game, team=team, travel_km=km, tz_shift=tz,
                            g4=int((past.date >= r.date - pd.Timedelta(days=4)).sum()),
                            g7=int((past.date >= r.date - pd.Timedelta(days=7)).sum())))
    f = pd.DataFrame(out)
    # goalie workload
    gk = d.dropna(subset=["goalie"]).sort_values("date")
    w = []
    for gid, z in gk.groupby("goalie"):
        dates = z.date.values
        for i, r in enumerate(z.itertuples()):
            w.append(dict(game=r.game, team=r.team, gk_starts7=int(((dates[:i] >= np.datetime64(r.date - pd.Timedelta(days=7)))).sum())))
    return f.merge(pd.DataFrame(w), on=["game", "team"], how="left").fillna({"gk_starts7": 0})


def lineup_feats(games, shots_xg, pg):
    """missing_xg: share of team's EW individual xG/game absent tonight (regulars not dressed)."""
    sk = pg[pg.pos != "goalies"][["game", "team", "player"]]
    ind = shots_xg[~shots_xg.empty_net].groupby(["game", "shooter"]).xg.sum().rename("ixg").reset_index()
    order = games[["game", "date"]].sort_values(["date", "game"]).reset_index(drop=True)
    order["k"] = np.arange(len(order))
    sk = sk.merge(order, on="game").merge(ind, left_on=["game", "player"], right_on=["game", "shooter"], how="left").fillna({"ixg": 0})
    out = []
    for team, z in sk.groupby("team"):
        gl = z[["game", "k"]].drop_duplicates().sort_values("k").game.tolist()
        hist = {}
        for i, gm in enumerate(gl):
            tonight = set(z[z.game == gm].player)
            recent = gl[max(0, i - 10):i]
            rz = z[z.game.isin(recent)]
            if len(recent) >= 5:
                cnt = rz.groupby("player").size(); rate = rz.groupby("player").ixg.mean()
                regs = cnt[cnt >= 5].index
                tot = rate[regs].sum()
                miss = rate[[p for p in regs if p not in tonight]].sum()
                out.append(dict(game=gm, team=team, missing_xg=miss / tot if tot > 0 else 0.0))
            else:
                out.append(dict(game=gm, team=team, missing_xg=0.0))
    return pd.DataFrame(out)


def close_xg(shots_xg):
    s = shots_xg[(~shots_xg.empty_net) & (shots_xg.own_sk == shots_xg.opp_sk) & (shots_xg.score_diff.abs() <= 1)]
    a = s.groupby(["game", "team"]).xg.sum().rename("close_ev_xgf").reset_index()
    o = a.rename(columns={"team": "opp_team", "close_ev_xgf": "close_ev_xga"})
    m = s[["game", "team", "opp"]].drop_duplicates()
    return m.merge(a, on=["game", "team"], how="left").merge(o, left_on=["game", "opp"], right_on=["game", "opp_team"], how="left")[
        ["game", "team", "close_ev_xgf", "close_ev_xga"]].fillna(0)
