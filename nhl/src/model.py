"""Bottom-up NHL game model (no market inputs). Walk-forward, leak-free.

1. xG: logistic regression on unblocked shot attempts (distance, angle, shot type, rebound, rush, strength state,
   empty net), refit at each season boundary on PRIOR seasons only (2023-24 uses itself: ratings only, never scored).
2. Team ratings before each game (exponentially weighted over that team's previous games, half-life HL games,
   shrunk toward league average with K pseudo-games):
     even-strength xG for / against, power-play opportunities drawn / taken, PP xG per opportunity, PK xGA per opp.
3. Goalies: goals saved above expected per unblocked shot faced (all prior games, shrunk with GK pseudo-shots);
   the starting goalie's rating scales the opponent's expected goals.
4. Expected regulation goals (home): lam = c * home_ice * [EV xGF_h * EV xGA_a / lg + PP_h] * goalie_a * rest_h
   (and symmetric for away); back-to-back and rest-day effects fitted.
5. Outcome: independent Poisson regulation goals + tie inflation (regulation draws are more common than Poisson
   says); OT/SO home win prob fitted. -> P(home wins incl. OT), P(total >= N), puck lines.
Global parameters fit on 2024-25 games; scored on 2025-26 and 2026-27 (HOLD), never refit on HOLD.
  python3 nhl/src/model.py fit
  python3 nhl/src/model.py kalshi     # compare to Kalshi NHL game / total prices (eda/data) -- evaluation only
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
TYPES = ["wrist", "snap", "slap", "backhand", "tip-in", "deflected", "wrap-around", "poke", "bat", "between-legs", "cradle"]


# ---------------------------------------------------------------- xG
def xg_features(s):
    X = pd.DataFrame({"dist": s.dist.fillna(40), "dist2": s.dist.fillna(40) ** 2 / 100, "ang": s.angle.fillna(30),
                      "reb": s.rebound.astype(float), "rush": s.rush.astype(float),
                      "pp": (s.own_sk > s.opp_sk).astype(float), "sh": (s.own_sk < s.opp_sk).astype(float),
                      "en": s.empty_net.astype(float)})
    for t in TYPES:
        X[f"t_{t}"] = (s.shot_type == t).astype(float)
    return X.values


def add_xg(shots, games):
    s = shots[shots.kind != "blocked-shot"].copy()
    s = s.merge(games[["game", "season"]], on="game")
    s["xg"] = np.nan
    for season in sorted(s.season.unique()):
        tr = s[s.season < season]
        if len(tr) < 20000:
            tr = s[s.season == season]
        m = LogisticRegression(max_iter=500, C=1.0).fit(xg_features(tr), tr.goal)
        idx = s.season == season
        s.loc[idx, "xg"] = m.predict_proba(xg_features(s[idx]))[:, 1]
    return s


# ---------------------------------------------------------------- per team-game aggregates
def team_games(s, games):
    s = s.copy()
    s["ev"] = s.own_sk == s.opp_sk
    s["ppst"] = s.own_sk > s.opp_sk
    agg = s[~s.empty_net].groupby(["game", "team"]).apply(lambda z: pd.Series({
        "ev_xgf": z.xg[z.ev].sum(), "pp_xgf": z.xg[z.ppst].sum(), "goals_ev": z.goal[z.ev].sum()}), include_groups=False).reset_index()
    rows = []
    for g in games.itertuples():
        for team, opp, home, pp_d, pp_t in ((g.home, g.away, 1, g.home_pp, g.away_pp), (g.away, g.home, 0, g.away_pp, g.home_pp)):
            rows.append(dict(game=g.game, date=g.date, season=g.season, team=team, opp=opp, home=home, pp_drawn=pp_d, pp_taken=pp_t))
    tg = pd.DataFrame(rows).merge(agg, on=["game", "team"], how="left").fillna({"ev_xgf": 0, "pp_xgf": 0})
    o = tg[["game", "team", "ev_xgf", "pp_xgf"]].rename(columns={"team": "opp", "ev_xgf": "ev_xga", "pp_xgf": "pk_xga"})
    tg = tg.merge(o, on=["game", "opp"])
    return tg.sort_values(["date", "game"]).reset_index(drop=True)


def pregame_ratings(tg, hl, k):
    """EW mean of each stat over the team's PREVIOUS games (current game excluded), shrunk to the running league mean."""
    cols = ["ev_xgf", "ev_xga", "pp_drawn", "pp_taken", "pp_xgf", "pk_xga"]
    tg = tg.copy()
    lam = 0.5 ** (1 / hl)
    out = {c: np.full(len(tg), np.nan) for c in cols}
    state = {}
    lg_sum = {c: 0.0 for c in cols}; lg_n = 0
    for i, r in enumerate(tg.itertuples()):
        st = state.get(r.team)
        lg = {c: (lg_sum[c] / lg_n if lg_n else np.nan) for c in cols}
        for c in cols:
            if st is None or np.isnan(lg[c]):
                out[c][i] = lg[c]
            else:
                w, v = st["w"], st[c]
                out[c][i] = (v + k * lg[c]) / (w + k)
        # update with this game
        st = state.setdefault(r.team, {"w": 0.0, **{c: 0.0 for c in cols}})
        st["w"] = st["w"] * lam + 1
        for c in cols:
            st[c] = st[c] * lam + getattr(r, c)
            lg_sum[c] += getattr(r, c)
        lg_n += 1
    for c in cols:
        tg[f"r_{c}"] = out[c]
    return tg


def goalie_ratings(s, gk):
    """Running GSAx per unblocked shot faced, shrunk with gk pseudo-shots; value BEFORE each game."""
    g = s[~s.empty_net & s.goalie.notna()].groupby(["game", "goalie"]).agg(xg=("xg", "sum"), ga=("goal", "sum"), n=("xg", "size")).reset_index()
    g = g.merge(s[["game"]].drop_duplicates().reset_index().rename(columns={"index": "order"}), on="game").sort_values("order")
    g[["cxg", "cga", "cn"]] = g.groupby("goalie")[["xg", "ga", "n"]].cumsum() - g[["xg", "ga", "n"]].values
    g["gsax_rate"] = (g.cxg - g.cga) / (g.cn + gk)          # >0 = saves more than expected per shot
    g["xg_per_shot"] = g.cxg / g.cn.replace(0, np.nan)
    return g[["game", "goalie", "gsax_rate"]]


# ---------------------------------------------------------------- game probabilities
def outcome_probs(lh, la, tie_infl, ot_home):
    """P(home win incl OT/SO), P(reg tie), total-goal distribution (regulation + 1 OT goal when tied)."""
    n = np.arange(0, 15)
    ph, pa = poisson.pmf(n[:, None], lh[None, :]), poisson.pmf(n[:, None], la[None, :])
    joint = ph[:, None, :] * pa[None, :, :]                  # [h, a, game]
    diag = np.eye(len(n), dtype=bool)[:, :, None]
    joint = np.where(diag, joint * tie_infl, joint)
    joint = joint / joint.sum((0, 1), keepdims=True)
    hw = np.tril(np.ones((len(n), len(n))), -1)[:, :, None]  # h > a
    p_h = (joint * hw).sum((0, 1)); p_t = (joint * diag).sum((0, 1))
    return p_h + p_t * ot_home, p_t, joint


def build(params):
    shots = pd.read_parquet(ROOT / "data/shots.parquet"); games = pd.read_parquet(ROOT / "data/games.parquet")
    games = games.sort_values(["date", "game"]).reset_index(drop=True)
    s = add_xg(shots, games)
    tg = pregame_ratings(team_games(s, games), params["hl"], params["k"])
    gr = goalie_ratings(s.sort_values(["game"]), params["gk"])
    g = games.copy()
    h = tg[tg.home == 1].set_index("game"); a = tg[tg.home == 0].set_index("game")
    for c in ["r_ev_xgf", "r_ev_xga", "r_pp_drawn", "r_pp_taken", "r_pp_xgf", "r_pk_xga"]:
        g[f"h_{c}"] = g.game.map(h[c]); g[f"a_{c}"] = g.game.map(a[c])
    gg = gr.set_index(["game", "goalie"]).gsax_rate
    g["h_gk"] = [gg.get((x, y), 0.0) if pd.notna(y) else 0.0 for x, y in zip(g.game, g.home_goalie)]
    g["a_gk"] = [gg.get((x, y), 0.0) if pd.notna(y) else 0.0 for x, y in zip(g.game, g.away_goalie)]
    d = pd.to_datetime(g.date)
    for side, team in (("h", "home"), ("a", "away")):
        last = {}
        rest = []
        for t_, dd in zip(g[team], d):
            other = None
            rest.append((dd - last[t_]).days if t_ in last else 5)
            last[t_] = dd
        g[f"{side}_rest"] = rest
    # also update "last" for the other side (a team plays home or away); recompute jointly
    alld = pd.concat([g[["game", "home"]].rename(columns={"home": "team"}), g[["game", "away"]].rename(columns={"away": "team"})])
    alld = alld.merge(g[["game", "date"]], on="game").sort_values(["date", "game"])
    alld["rest"] = alld.groupby("team").date.transform(lambda x: pd.to_datetime(x).diff().dt.days).fillna(5)
    rmap = alld.set_index(["game", "team"]).rest
    g["h_rest"] = [rmap.get((x, t_), 5) for x, t_ in zip(g.game, g.home)]
    g["a_rest"] = [rmap.get((x, t_), 5) for x, t_ in zip(g.game, g.away)]
    g["reg_tie"] = (g.last_period != "REG").astype(int)
    g["home_win"] = (g.home_goals > g.away_goals).astype(int)
    return g, s


def lambdas(g, th):
    c, hi, b2b, gw, ppw = th
    lg_ev = (g.h_r_ev_xgf + g.a_r_ev_xgf).mean() / 2
    ev_h = g.h_r_ev_xgf * g.a_r_ev_xga / lg_ev; ev_a = g.a_r_ev_xgf * g.h_r_ev_xga / lg_ev
    lg_pp = (g.h_r_pp_drawn + g.a_r_pp_drawn).mean() / 2
    ppo_h = g.h_r_pp_drawn * g.a_r_pp_taken / lg_pp; ppo_a = g.a_r_pp_drawn * g.h_r_pp_taken / lg_pp
    pp_eff_h = g.h_r_pp_xgf / g.h_r_pp_drawn.clip(lower=0.5); pp_eff_a = g.a_r_pp_xgf / g.a_r_pp_drawn.clip(lower=0.5)
    pk_h = g.h_r_pk_xga / g.h_r_pp_taken.clip(lower=0.5); pk_a = g.a_r_pk_xga / g.a_r_pp_taken.clip(lower=0.5)
    lg_eff = (pp_eff_h.mean() + pp_eff_a.mean()) / 2
    pp_h = ppw * ppo_h * pp_eff_h * pk_a / lg_eff; pp_a = ppw * ppo_a * pp_eff_a * pk_h / lg_eff
    lh = c * hi * (ev_h + pp_h) * (1 - gw * g.a_gk * 10) * np.where(g.h_rest <= 1, b2b, 1.0)
    la = c / hi * (ev_a + pp_a) * (1 - gw * g.h_gk * 10) * np.where(g.a_rest <= 1, b2b, 1.0)
    return np.clip(lh, 0.5, 8).values, np.clip(la, 0.5, 8).values


def nll(th, g):
    lh, la = lambdas(g, th[:5])
    tie_infl, ot_home = th[5], th[6]
    p_home, p_tie, joint = outcome_probs(lh, la, tie_infl, ot_home)
    rh, ra = g.reg_home.clip(upper=14).values.astype(int), g.reg_away.clip(upper=14).values.astype(int)
    p_score = joint[rh, ra, np.arange(len(g))]
    return -np.mean(np.log(np.clip(p_score, 1e-9, 1)))


def fit():
    best = None
    for hl in (10, 20, 40):
        for k in (5, 15):
            params = dict(hl=hl, k=k, gk=600)
            g, s = build(params)
            g = g.dropna(subset=["h_r_ev_xgf", "a_r_ev_xgf"])
            tr = g[g.season == 20242025]
            th0 = np.array([1.0, 1.04, 0.97, 1.0, 1.0, 1.25, 0.52])
            bnds = [(0.6, 1.6), (0.95, 1.15), (0.85, 1.05), (0.0, 3.0), (0.0, 2.0), (1.0, 1.6), (0.4, 0.6)]
            r = minimize(nll, th0, args=(tr,), bounds=bnds, method="L-BFGS-B")
            print(f"hl={hl} k={k}: train NLL {r.fun:.4f} params {np.round(r.x, 3).tolist()}", flush=True)
            if best is None or r.fun < best[0]:
                best = (r.fun, params, r.x)
    params, th = best[1], best[2]
    g, s = build(params)
    g = g.dropna(subset=["h_r_ev_xgf", "a_r_ev_xgf"])
    lh, la = lambdas(g, th[:5])
    p_home, p_tie, joint = outcome_probs(lh, la, th[5], th[6])
    g["p_home"], g["p_tie"], g["exp_total"] = p_home, p_tie, lh + la
    ll = lambda p, y: float(-np.mean(y * np.log(np.clip(p, 1e-4, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-4, 1))))
    md = ["# NHL bottom-up model (no market data) — walk-forward", "",
          f"chosen ratings: {params}; fitted [scale, home ice, b2b, goalie weight, PP weight, tie inflation, OT home win] "
          f"= {np.round(th, 3).tolist()} (fit on 2024-25 only)", ""]
    rows = []
    for season in (20242025, 20252026, 20262027):
        z = g[g.season == season]
        if z.empty:
            continue
        rows.append(dict(season=season, games=len(z), role="fit" if season == 20242025 else "HOLD",
                         logloss_model=ll(z.p_home, z.home_win), logloss_home_rate=ll(np.full(len(z), g[g.season == 20242025].home_win.mean()), z.home_win),
                         brier=float(np.mean((z.p_home - z.home_win) ** 2)), pred_ties=z.p_tie.mean(), actual_ties=z.reg_tie.mean(),
                         pred_goals=z.exp_total.mean(), actual_reg_goals=(z.reg_home + z.reg_away).mean()))
    md += ["## Win probability (incl. OT/SO)", pd.DataFrame(rows).round(4).to_markdown(index=False), ""]
    z = g[g.season >= 20252026].copy()
    z["band"] = pd.cut(z.p_home, [0, .35, .45, .55, .65, 1])
    md += ["## Calibration on HOLD", z.groupby("band", observed=True).agg(n=("home_win", "size"), pred=("p_home", "mean"),
                                                                         actual=("home_win", "mean")).round(3).to_markdown(), ""]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/model.md").write_text("\n".join(md))
    json.dump(dict(params=params, theta=th.tolist()), open(ROOT / "data/model_params.json", "w"))
    g.to_parquet(ROOT / "data/predictions.parquet")
    print("\n".join(md))


if __name__ == "__main__":
    {"fit": fit}[sys.argv[1]]()
