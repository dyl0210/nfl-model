"""Leak-free adjusted efficiency ratings (KenPom-style), re-solved every game day.

For game day D in season S, fit on all season-S games BEFORE D:
    points per 100 poss (team i vs j) = avg + O_i + D_j + hca*(home ±1/2, 0 if neutral)
    possessions                       = avg_pace + T_i + T_j
as weighted ridge regressions (recency half-life HL days). Each team also gets a prior pseudo-
game pulling it toward PRIOR_KEEP x last season's final rating (worth PRIOR_GAMES games), so early
November predictions aren't garbage. Predictions for day D use only that fit.

  python3 src/ratings.py   -> data/preds.parquet (pred_margin = home - away, pred_total)
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, vstack
from scipy.sparse.linalg import lsqr

ROOT = Path(__file__).resolve().parents[1]
HL = 45.0            # recency half-life (days)
PRIOR_KEEP = 0.6     # fraction of last season's rating carried into the preseason prior
PRIOR_GAMES = 4.0    # prior weight, in games
RIDGE = 1.0


def fit(g, teams, prior_o, prior_d, prior_t, day):
    """Return dict of O, D, T ratings, hca, averages from games g (all before day)."""
    idx = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    age = (day - g.date).dt.days.values
    w = 0.5 ** (age / HL)
    h, a = g.home_id.map(idx).values, g.away_id.map(idx).values
    loc = np.where(g.neutral.values, 0.0, 1.0)
    eff_h = 100 * g.home_score.values / g.poss.values
    eff_a = 100 * g.away_score.values / g.poss.values
    avg = np.average(np.r_[eff_h, eff_a], weights=np.r_[w, w])
    m = len(g)
    # offense/defense design: cols [O_0..O_n-1, D_0..D_n-1, hca]
    rows = np.r_[np.arange(m), np.arange(m), np.arange(m), np.arange(m, 2 * m), np.arange(m, 2 * m), np.arange(m, 2 * m)]
    cols = np.r_[h, n + a, np.full(m, 2 * n), a, n + h, np.full(m, 2 * n)]
    vals = np.r_[np.ones(m), np.ones(m), loc / 2, np.ones(m), np.ones(m), -loc / 2]
    X = csr_matrix((vals, (rows, cols)), shape=(2 * m, 2 * n + 1))
    y = np.r_[eff_h, eff_a] - avg
    sw = np.sqrt(np.r_[w, w])
    # prior pseudo-observations + ridge
    P = csr_matrix((np.ones(2 * n), (np.arange(2 * n), np.arange(2 * n))), shape=(2 * n, 2 * n + 1))
    py = np.r_[prior_o, prior_d]
    A = vstack([X.multiply(sw[:, None]), P * np.sqrt(PRIOR_GAMES + RIDGE)])
    b = np.r_[y * sw, py * np.sqrt(PRIOR_GAMES + RIDGE)]
    sol = lsqr(A.tocsr(), b, atol=1e-8, btol=1e-8)[0]
    O, D, hca = sol[:n], sol[n:2 * n], sol[2 * n]
    # tempo
    pace = g.poss.values
    pavg = np.average(pace, weights=w)
    Xt = csr_matrix((np.ones(2 * m), (np.r_[np.arange(m), np.arange(m)], np.r_[h, a])), shape=(m, n))
    Pt = csr_matrix((np.ones(n), (np.arange(n), np.arange(n))), shape=(n, n))
    At = vstack([Xt.multiply(np.sqrt(w)[:, None]), Pt * np.sqrt(PRIOR_GAMES + RIDGE)])
    bt = np.r_[(pace - pavg) * np.sqrt(w), prior_t * np.sqrt(PRIOR_GAMES + RIDGE)]
    T = lsqr(At.tocsr(), bt, atol=1e-8, btol=1e-8)[0]
    return dict(O=dict(zip(teams, O)), D=dict(zip(teams, D)), T=dict(zip(teams, T)), hca=hca, avg=avg, pavg=pavg)


def main():
    d = pd.read_parquet(ROOT / "data/games.parquet")
    d = d[d.poss.notna() & (d.poss > 40)].copy()
    # Drop games vs non-Division-I opponents (teams with < 8 games in the season, or < 8 so far in
    # the season in progress): they have no prior, get blown out at home and wreck early ratings.
    cnt = pd.concat([d[["season", "home_id"]].rename(columns={"home_id": "t"}),
                     d[["season", "away_id"]].rename(columns={"away_id": "t"})]).value_counts()
    full = d.season.max()
    thr = lambda s: 8 if s != full else 4
    d1 = {(s, t) for (s, t), c in cnt.items() if c >= thr(s)}
    d = d[[(s, h) in d1 and (s, a) in d1 for s, h, a in zip(d.season, d.home_id, d.away_id)]].copy()
    d["day"] = d.date.dt.normalize()
    preds = []
    last = {"O": {}, "D": {}, "T": {}}
    for s in sorted(d.season.unique()):
        g = d[d.season == s]
        teams = sorted(set(g.home_id) | set(g.away_id))
        po = np.array([PRIOR_KEEP * last["O"].get(t, 0.0) for t in teams])
        pdf = np.array([PRIOR_KEEP * last["D"].get(t, 0.0) for t in teams])
        pt = np.array([PRIOR_KEEP * last["T"].get(t, 0.0) for t in teams])
        days = sorted(g.day.unique())
        r = None
        for day in days:
            hist = g[g.day < day]
            today = g[g.day == day]
            if len(hist) >= 50:
                r = fit(hist, teams, po, pdf, pt, day)
            for x in today.itertuples():
                if r is None:
                    O, D, T = last["O"], last["D"], last["T"]
                    hca, avg, pavg = 3.0, 103.0, 68.0
                    k = PRIOR_KEEP
                else:
                    O, D, T, hca, avg, pavg, k = r["O"], r["D"], r["T"], r["hca"], r["avg"], r["pavg"], 1.0
                oh, dh, th = k * O.get(x.home_id, 0), k * D.get(x.home_id, 0), k * T.get(x.home_id, 0)
                oa, da, ta = k * O.get(x.away_id, 0), k * D.get(x.away_id, 0), k * T.get(x.away_id, 0)
                loc = 0.0 if x.neutral else 1.0
                pace = pavg + th + ta
                eh = avg + oh + da + loc * hca / 2
                ea = avg + oa + dh - loc * hca / 2
                preds.append((x.game_id, (eh - ea) * pace / 100, (eh + ea) * pace / 100, pace, hca,
                              (g.day < day).sum()))
        if r is not None:
            last = {"O": r["O"], "D": r["D"], "T": r["T"]}
        print(s, "done; final hca (pts/100) %.2f" % (r["hca"] if r else np.nan), flush=True)
    p = pd.DataFrame(preds, columns=["game_id", "pred_margin", "pred_total", "pred_pace", "hca", "n_prior_games"])
    out = d.merge(p, on="game_id")
    out.to_parquet(ROOT / "data/preds.parquet")
    e = out[out.season >= 2016]
    print("margin MAE %.2f, total MAE %.2f (2016+)" % ((e.home_score - e.away_score - e.pred_margin).abs().mean(),
                                                         (e.home_score + e.away_score - e.pred_total).abs().mean()))


if __name__ == "__main__":
    main()
