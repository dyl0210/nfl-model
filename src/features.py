"""Build one row per game with pre-game features only (no look-ahead).

Every team rating used for a game is computed from games played strictly
before that game's date. Ratings are updated *after* each game is recorded.
"""
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"

STATS = ["epa", "epa_n", "sr", "pass_epa", "rush_epa"]
HALF_LIFE_GAMES = 6        # EW decay for in-season form
SEASON_CARRY = 0.5         # fraction of last season's rating kept at season start
ELO_K, ELO_HFA, ELO_CARRY = 20.0, 48.0, 0.67


def load():
    g = pd.read_csv(DATA / "games.csv")
    g = g[g.season >= 2006].copy()
    # nflverse pbp uses current franchise codes for every season; games.csv uses historical ones
    relocated = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
    g["home_team"] = g.home_team.replace(relocated)
    g["away_team"] = g.away_team.replace(relocated)
    g["gameday"] = pd.to_datetime(g.gameday)
    g = g.sort_values(["gameday", "game_id"]).reset_index(drop=True)
    tg = pd.read_parquet(DATA / "team_games.parquet")
    played = g[g.result.notna()]
    joined = played.game_id.map(tg.groupby("game_id").size()).fillna(0)
    assert (joined == 2).mean() > 0.999, f"pbp join broken: {(joined != 2).sum()} games unmatched"
    return g, tg


def build():
    g, tg = load()
    off = tg.set_index(["game_id", "posteam"])
    alpha = 1 - 0.5 ** (1 / HALF_LIFE_GAMES)

    # running state per team
    o = {}      # offense EW means: team -> np.array(len(STATS))
    d = {}      # defense EW means (EPA allowed)
    n = {}      # games seen this season (for shrinkage)
    elo = {}
    starter = {}  # team -> last QB id
    cur_season = None
    rows = []

    for r in g.itertuples(index=False):
        if r.season != cur_season:                      # season rollover: regress
            cur_season = r.season
            for t in list(o):
                o[t] *= SEASON_CARRY; d[t] *= SEASON_CARRY; n[t] = 0
            for t in list(elo):
                elo[t] = 1500 + ELO_CARRY * (elo[t] - 1500)

        h, a = r.home_team, r.away_team
        for t in (h, a):
            o.setdefault(t, np.zeros(len(STATS))); d.setdefault(t, np.zeros(len(STATS)))
            n.setdefault(t, 0); elo.setdefault(t, 1500.0)

        neutral = r.location == "Neutral"
        feat = dict(
            game_id=r.game_id, season=r.season, week=r.week, game_type=r.game_type,
            gameday=r.gameday, home=h, away=a, result=r.result, total=r.total,
            spread_line=r.spread_line, total_line=r.total_line,
            home_ml=r.home_moneyline, away_ml=r.away_moneyline,
            home_spread_odds=r.home_spread_odds, away_spread_odds=r.away_spread_odds,
            over_odds=r.over_odds, under_odds=r.under_odds,
            neutral=int(neutral), div=r.div_game,
            rest_diff=(r.home_rest - r.away_rest),
            dome=int(r.roof in ("dome", "closed")),
            wind=(0 if r.roof in ("dome", "closed") else (r.wind if pd.notna(r.wind) else 8)),
            elo_diff=elo[h] - elo[a] + (0 if neutral else ELO_HFA),
            h_games=n[h], a_games=n[a],
            h_qb_change=int(h in starter and starter[h] != r.home_qb_id),
            a_qb_change=int(a in starter and starter[a] != r.away_qb_id),
        )
        for i, s in enumerate(STATS):
            feat[f"h_off_{s}"], feat[f"a_off_{s}"] = o[h][i], o[a][i]
            feat[f"h_def_{s}"], feat[f"a_def_{s}"] = d[h][i], d[a][i]
            # matchup: my offense vs their defense (def stat = EPA allowed)
            feat[f"diff_{s}"] = (o[h][i] + d[a][i]) - (o[a][i] + d[h][i])
            feat[f"sum_{s}"] = (o[h][i] + d[a][i]) + (o[a][i] + d[h][i])
        rows.append(feat)

        # ---- post-game updates (only if game has been played) ----
        if pd.isna(r.result):
            continue
        for t, opp in ((h, a), (a, h)):
            key = (r.game_id, t)
            if key in off.index:
                x = off.loc[key, STATS].astype(float).fillna(0).values
                o[t] = (1 - alpha) * o[t] + alpha * x
                d[opp] = (1 - alpha) * d[opp] + alpha * x
        n[h] += 1; n[a] += 1
        starter[h], starter[a] = r.home_qb_id, r.away_qb_id
        # Elo with margin-of-victory multiplier (538 style)
        exp_h = 1 / (1 + 10 ** (-(feat["elo_diff"]) / 400))
        mov = np.log(abs(r.result) + 1) * 2.2 / (abs(feat["elo_diff"]) * 0.001 + 2.2)
        act = 1.0 if r.result > 0 else (0.5 if r.result == 0 else 0.0)
        delta = ELO_K * mov * (act - exp_h)
        elo[h] += delta; elo[a] -= delta

    df = pd.DataFrame(rows)
    df.to_parquet(DATA / "features.parquet")
    return df


if __name__ == "__main__":
    df = build()
    print(df.shape)
    print(df[df.season == 2026].tail(20)[["game_id", "gameday", "spread_line", "result", "elo_diff", "diff_epa"]])
