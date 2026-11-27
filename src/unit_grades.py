"""PFF-style unit grades built from free nflverse play-by-play (no PFF data used —
PFF's terms forbid scraping or copying their grades).

Per team-game:
  run_epa / run_sr / stuff_rate / explosive_run   (offense; same stats allowed for defense)
  pass_pro: sack_rate + qb_hit_rate per dropback allowed      (offense line + QB)
  pass_rush: sack_rate + qb_hit_rate per dropback generated   (defense front)
  explosive_pass rate, early-down pass EPA
Then exponentially-weighted pre-game ratings (same scheme as features.py) and
matchup features: home run O vs away run D, home pass pro vs away pass rush, etc.

  python3 src/unit_grades.py         # builds data/unit_games.parquet + data/unit_feats.parquet
"""
import io
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{y}.parquet"
COLS = ["game_id", "season", "week", "posteam", "defteam", "epa", "success", "rush", "pass",
        "qb_dropback", "sack", "qb_hit", "yards_gained", "play_type", "down"]
STATS = ["run_epa", "run_sr", "stuff", "expl_run", "sack_rate", "hit_rate", "expl_pass", "early_pass_epa"]
HALF_LIFE, CARRY = 6, 0.5


def unit_games(y):
    raw = urllib.request.urlopen(URL.format(y=y), timeout=180).read()
    p = pq.read_table(io.BytesIO(raw), columns=COLS).to_pandas()
    p = p[p.posteam.notna() & p.play_type.isin(["run", "pass"])]
    r = p[p.rush == 1]
    d = p[p.qb_dropback == 1]
    key = ["game_id", "season", "week", "posteam", "defteam"]
    a = r.groupby(key).agg(run_epa=("epa", "mean"), run_sr=("success", "mean"),
                           stuff=("yards_gained", lambda x: (x <= 0).mean()),
                           expl_run=("yards_gained", lambda x: (x >= 10).mean()))
    b = d.groupby(key).agg(sack_rate=("sack", "mean"), hit_rate=("qb_hit", "mean"),
                           expl_pass=("yards_gained", lambda x: (x >= 20).mean()))
    c = d[d.down.isin([1, 2])].groupby(key).agg(early_pass_epa=("epa", "mean"))
    return a.join(b, how="outer").join(c, how="outer").reset_index()


def build_games():
    out = pd.concat([unit_games(y) for y in range(2006, 2027)], ignore_index=True)
    out.to_parquet(ROOT / "data/unit_games.parquet")
    return out


def build_feats():
    ug = pd.read_parquet(ROOT / "data/unit_games.parquet").set_index(["game_id", "posteam"])
    g = pd.read_csv(ROOT / "data/games.csv")
    g = g[g.season >= 2006].copy()
    rel = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
    g["home_team"] = g.home_team.replace(rel); g["away_team"] = g.away_team.replace(rel)
    g = g.sort_values(["gameday", "game_id"])
    alpha = 1 - 0.5 ** (1 / HALF_LIFE)
    # league-average start values so early-season ratings aren't biased toward 0
    base = ug[STATS].mean().values
    o, d, season = {}, {}, None
    rows = []
    for r in g.itertuples(index=False):
        if r.season != season:
            season = r.season
            for t in o:
                o[t] = base + CARRY * (o[t] - base); d[t] = base + CARRY * (d[t] - base)
        h, a = r.home_team, r.away_team
        for t in (h, a):
            o.setdefault(t, base.copy()); d.setdefault(t, base.copy())
        f = {"game_id": r.game_id}
        S = {s: i for i, s in enumerate(STATS)}
        for side, off, dfn in (("h", h, a), ("a", a, h)):
            # matchup = my offense's rate + their defense's allowed rate (centred)
            for s, i in S.items():
                f[f"{side}_m_{s}"] = (o[off][i] - base[i]) + (d[dfn][i] - base[i])
        # signed so positive = good for home
        for s in STATS:
            sign = -1 if s in ("stuff", "sack_rate", "hit_rate") else 1
            f[f"u_{s}"] = sign * (f[f"h_m_{s}"] - f[f"a_m_{s}"])
            f[f"usum_{s}"] = f[f"h_m_{s}"] + f[f"a_m_{s}"]
        rows.append(f)
        if pd.isna(r.result):
            continue
        for t, opp in ((h, a), (a, h)):
            k = (r.game_id, t)
            if k in ug.index:
                x = ug.loc[k, STATS].astype(float).values
                x = np.where(np.isnan(x), base, x)
                o[t] = (1 - alpha) * o[t] + alpha * x
                d[opp] = (1 - alpha) * d[opp] + alpha * x
    out = pd.DataFrame(rows)
    out.to_parquet(ROOT / "data/unit_feats.parquet")
    return out


if __name__ == "__main__":
    if not (ROOT / "data/unit_games.parquet").exists():
        print(build_games().shape)
    f = build_feats()
    print(f.shape); print(f.describe().T.round(4).head(20))
