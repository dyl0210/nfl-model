"""DEV diagnostics on 2025 games (no Kalshi data needed): team volume bias and player-level PIT
(percentile of the actual stat inside the simulated distribution; calibrated -> uniform, mean 0.5, sd 0.289).
  python3 src/gsim/diag.py [n_games]
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from data import snaps
from sim import Sim

def actual_stats(pg):
    a = {}
    t = pg[pg.is_tgt]
    for pid, x in t.groupby("receiver_player_id"):
        a.setdefault(pid, {}).update(rec=x.complete_pass.sum(), recyds=x.receiving_yards.fillna(0).sum(), tgt=len(x))
    r = pg[pg.is_rush]
    for pid, x in r.groupby("rusher_player_id"):
        a.setdefault(pid, {}).update(rshyds=x.rushing_yards.fillna(0).sum(), car=len(x))
    d = pg[pg.is_db & pg.passer_player_id.notna()]
    for pid, x in d.groupby("passer_player_id"):
        a.setdefault(pid, {}).update(passyds=x.passing_yards.fillna(0).sum(), passtd=(x.pass_touchdown == 1).sum())
    return a

def main(n=80, prm=None, quiet=False):
    S = Sim(prm=prm)
    g = pd.read_csv(Path(__file__).resolve().parents[2] / "data/games.csv")
    g = g[(g.season == 2025) & (g.game_type == "REG") & (g.week >= 4) & g.result.notna()].sample(n, random_state=1)
    sn = snaps(); sn = sn[(sn.season == 2025) & (sn.offense_snaps > 0)]
    rows, team = [], []
    rng = np.random.default_rng(0)
    for i, r in enumerate(g.itertuples()):
        pg = S.p[S.p.game_id == r.game_id]
        actives = {S.pfr2gsis.get(x) for x in sn[sn.game_id == r.game_id].pfr_player_id} - {None}
        qbs = {t: pg[(pg.posteam == t) & pg.is_db].passer_player_id.value_counts().index[0] for t in (r.home_team, r.away_team)}
        res, tm = S.game(r.home_team, r.away_team, r.spread_line, r.total_line, r.gameday, actives, qbs, N=3000, seed=i)
        act = actual_stats(pg)
        for t in (r.home_team, r.away_team):
            x = pg[pg.posteam == t]
            team.append(dict(sim_tgt=tm[t]["tgt"].mean(), act_tgt=x.is_tgt.sum(), sim_rush=tm[t]["rush"].mean(), act_rush=x.is_rush.sum(),
                             sim_db=tm[t]["db"].mean(), act_db=x.is_db.sum(), sim_pts=tm[t]["pts"].mean()))
        for pid, s in res.items():
            for st in ("rec", "recyds", "rshyds", "passyds", "tgt", "car"):
                if st not in s:
                    continue
                y = act.get(pid, {}).get(st, 0)
                v = s[st]
                if v.mean() < 0.5 and y == 0:
                    continue
                pit = (v < y).mean() + rng.random() * (v == y).mean()
                rows.append(dict(stat=st, pid=pid, sim_mean=v.mean(), sim_sd=v.std(), act=y, pit=pit))
    d = pd.DataFrame(rows); t = pd.DataFrame(team)
    if not quiet:
        print(t.mean().round(2).to_string())
        print(d.groupby("stat").agg(n=("pit", "size"), sim_mean=("sim_mean", "mean"), act_mean=("act", "mean"), sim_sd=("sim_sd", "mean"),
                                    pit_mean=("pit", "mean"), pit_sd=("pit", "std"),
                                    tail_lo=("pit", lambda p: (p < .05).mean()), tail_hi=("pit", lambda p: (p > .95).mean())).round(3).to_string())
    return d, t

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 80)
