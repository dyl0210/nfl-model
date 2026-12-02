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

sys.path.insert(0, str(Path(__file__).parent))
EXTRA = ["missing_xg", "travel", "tz", "density", "gk_load"]      # ablation switches; betas fitted when switched on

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


def goalie_ratings(s, gk, hl_shots=None):
    """GSAx per unblocked shot faced BEFORE each game, shrunk with gk pseudo-shots.
    hl_shots=None: career (all prior shots equal). Otherwise exponentially weighted by shots faced: a shot hl_shots
    shots ago counts half -> blends career level with current form (half-life tuned on the fit season)."""
    g = s[~s.empty_net & s.goalie.notna()].groupby(["game", "goalie"]).agg(xg=("xg", "sum"), ga=("goal", "sum"), n=("xg", "size")).reset_index()
    order = s[["game"]].drop_duplicates().reset_index(drop=True).reset_index().rename(columns={"index": "order"})
    g = g.merge(order, on="game").sort_values("order")
    out = []
    for gid, z in g.groupby("goalie"):
        sx = sg = sn = 0.0
        for r in z.itertuples():
            out.append((r.game, gid, (sx - sg) / (sn + gk)))
            d = 0.5 ** (r.n / hl_shots) if hl_shots else 1.0
            sx, sg, sn = sx * d + r.xg, sg * d + r.ga, sn * d + r.n
    return pd.DataFrame(out, columns=["game", "goalie", "gsax_rate"])


def goalie_now(s, gk, hl_shots=None):
    """Current rating per goalie (after all games so far) -- for tonight's unplayed games."""
    g = s[~s.empty_net & s.goalie.notna()].groupby(["game", "goalie"]).agg(xg=("xg", "sum"), ga=("goal", "sum"), n=("xg", "size")).reset_index()
    order = s[["game"]].drop_duplicates().reset_index(drop=True).reset_index().rename(columns={"index": "order"})
    g = g.merge(order, on="game").sort_values("order")
    res = {}
    for gid, z in g.groupby("goalie"):
        sx = sg = sn = 0.0
        for r in z.itertuples():
            d = 0.5 ** (r.n / hl_shots) if hl_shots else 1.0
            sx, sg, sn = sx * d + r.xg, sg * d + r.ga, sn * d + r.n
        res[gid] = (sx - sg) / (sn + gk)
    return res


# ---------------------------------------------------------------- game probabilities
def outcome_probs(lh, la, tie_infl, ot_home):
    """P(home win incl OT/SO), P(reg tie), total-goal distribution (regulation + 1 OT goal when tied)."""
    n = np.arange(0, 15)
    ph, pa = poisson.pmf(n[:, None], lh[None, :]), poisson.pmf(n[:, None], la[None, :])
    joint = ph[:, None, :] * pa[None, :, :]                  # [h, a, game]
    diag = np.eye(len(n), dtype=bool)[:, :, None]
    joint = np.where(diag, joint * np.broadcast_to(np.asarray(tie_infl, float), joint.shape[2:])[None, None, :], joint)
    joint = joint / joint.sum((0, 1), keepdims=True)
    hw = np.tril(np.ones((len(n), len(n))), -1)[:, :, None]  # h > a
    p_h = (joint * hw).sum((0, 1)); p_t = (joint * diag).sum((0, 1))
    return p_h + p_t * ot_home, p_t, joint


def build(params):
    shots = pd.read_parquet(ROOT / "data/shots.parquet"); games = pd.read_parquet(ROOT / "data/games.parquet")
    games = games.sort_values(["date", "game"]).reset_index(drop=True)
    s = add_xg(shots, games)
    tg = pregame_ratings(team_games(s, games), params["hl"], params["k"])
    gr = goalie_ratings(s.sort_values(["game"]), params["gk"], params.get("gk_hl"))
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
    # extra features (travel, time zones, density, goalie workload, lineup missing-xG, close-score xG)
    import extras
    sf = extras.schedule_feats(games)
    if (ROOT / "data/player_games.parquet").exists():
        lf = extras.lineup_feats(games, s, pd.read_parquet(ROOT / "data/player_games.parquet"))
        sf = sf.merge(lf, on=["game", "team"], how="left")
    else:
        sf["missing_xg"] = 0.0
    sf = sf.fillna(0.0).set_index(["game", "team"])
    for side, team in (("h", "home"), ("a", "away")):
        for c in ["travel_km", "tz_shift", "g4", "g7", "gk_starts7", "missing_xg"]:
            g[f"{side}_{c}"] = [sf[c].get((x, t_), 0.0) for x, t_ in zip(g.game, g[team])]
    g["reg_tie"] = (g.last_period != "REG").astype(int)
    # rolling league environment from the PREVIOUS 1000 games only: home/away regulation-goal ratio and tie rate
    hg, ag, tie = g.reg_home.astype(float), g.reg_away.astype(float), g.reg_tie.astype(float)
    g["roll_home"] = (hg.shift().rolling(1000, min_periods=200).sum() / ag.shift().rolling(1000, min_periods=200).sum()).fillna(1.08)
    g["roll_tie"] = tie.shift().rolling(1000, min_periods=200).mean().fillna(0.21)
    g["home_win"] = (g.home_goals > g.away_goals).astype(int)
    return g, s


def extra_mult(g, side, other, betas):
    """Multiplicative adjustment to `side`'s expected goals from both teams' situational features."""
    m = np.ones(len(g))
    b = dict(betas)
    if "missing_xg" in b: m *= np.exp(-b["missing_xg"] * g[f"{side}_missing_xg"].values)        # own scorers out
    if "travel" in b:     m *= np.exp(-b["travel"] * g[f"{side}_travel_km"].values / 1000)        # own travel
    if "tz" in b:         m *= np.exp(-b["tz"] * np.abs(g[f"{side}_tz_shift"].values))
    if "density" in b:    m *= np.exp(-b["density"] * (g[f"{side}_g4"].values >= 2))              # 3 in 4 nights
    if "gk_load" in b:    m *= np.exp(b["gk_load"] * (g[f"{other}_gk_starts7"].values >= 3))       # tired opposing goalie
    return m


def lambdas(g, th, betas=()):
    c, hi, b2b, gw, ppw = th
    lg_ev = (g.h_r_ev_xgf + g.a_r_ev_xgf).mean() / 2
    ev_h = g.h_r_ev_xgf * g.a_r_ev_xga / lg_ev; ev_a = g.a_r_ev_xgf * g.h_r_ev_xga / lg_ev
    lg_pp = (g.h_r_pp_drawn + g.a_r_pp_drawn).mean() / 2
    ppo_h = g.h_r_pp_drawn * g.a_r_pp_taken / lg_pp; ppo_a = g.a_r_pp_drawn * g.h_r_pp_taken / lg_pp
    pp_eff_h = g.h_r_pp_xgf / g.h_r_pp_drawn.clip(lower=0.5); pp_eff_a = g.a_r_pp_xgf / g.a_r_pp_drawn.clip(lower=0.5)
    pk_h = g.h_r_pk_xga / g.h_r_pp_taken.clip(lower=0.5); pk_a = g.a_r_pk_xga / g.a_r_pp_taken.clip(lower=0.5)
    lg_eff = (pp_eff_h.mean() + pp_eff_a.mean()) / 2
    pp_h = ppw * ppo_h * pp_eff_h * pk_a / lg_eff; pp_a = ppw * ppo_a * pp_eff_a * pk_h / lg_eff
    hr = np.sqrt(g.roll_home.values)                       # rolling home-ice split; `hi` is a small fitted tweak
    lh = c * hi * hr * (ev_h + pp_h) * (1 - gw * g.a_gk * 10) * np.where(g.h_rest <= 1, b2b, 1.0)
    la = c / hi / hr * (ev_a + pp_a) * (1 - gw * g.h_gk * 10) * np.where(g.a_rest <= 1, b2b, 1.0)
    lh = lh * extra_mult(g, "h", "a", betas); la = la * extra_mult(g, "a", "h", betas)
    return np.clip(np.asarray(lh), 0.5, 8), np.clip(np.asarray(la), 0.5, 8)


def nll(th, g, active=()):
    lh, la = lambdas(g, th[:5], list(zip(active, th[7:])))
    tie_infl, ot_home = th[5] * (g.roll_tie.values / 0.21), th[6]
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
            th0 = np.array([1.0, 1.0, 0.97, 1.0, 1.0, 1.25, 0.52])
            bnds = [(0.6, 1.6), (0.9, 1.1), (0.85, 1.05), (0.0, 3.0), (0.0, 2.0), (1.0, 1.6), (0.4, 0.6)]
            r = minimize(nll, th0, args=(tr,), bounds=bnds, method="L-BFGS-B")
            print(f"hl={hl} k={k}: train NLL {r.fun:.4f} params {np.round(r.x, 3).tolist()}", flush=True)
            if best is None or r.fun < best[0]:
                best = (r.fun, params, r.x)
    params, th = best[1], best[2]
    g, s = build(params)
    g = g.dropna(subset=["h_r_ev_xgf", "a_r_ev_xgf"])
    prev = json.load(open(ROOT / "data/model_params.json")) if (ROOT / "data/model_params.json").exists() else {}
    active = prev.get("active", []) if prev.get("params") == params else []
    if active:                         # re-fit base + the extra features the ablation kept (still on 2024-25 only)
        tr = g[g.season == 20242025]
        bnds = [(0.6, 1.6), (0.95, 1.15), (0.85, 1.05), (0.0, 3.0), (0.0, 2.0), (1.0, 1.6), (0.4, 0.6)] + [(-1, 2)] * len(active)
        r = minimize(nll, np.r_[th, [0.05] * len(active)], args=(tr, tuple(active)), bounds=bnds, method="L-BFGS-B")
        th = r.x
    lh, la = lambdas(g, th[:5], list(zip(active, th[7:])))
    p_home, p_tie, joint = outcome_probs(lh, la, th[5] * (g.roll_tie.values / 0.21), th[6])
    g["p_home"], g["p_tie"], g["exp_total"] = p_home, p_tie, lh + la
    ll = lambda p, y: float(-np.mean(y * np.log(np.clip(p, 1e-4, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-4, 1))))
    md = ["# NHL bottom-up model (no market data) — walk-forward", "",
          f"extras kept by ablation: {active}; chosen ratings: {params}; fitted [scale, home ice, b2b, goalie weight, PP weight, tie inflation, OT home win] "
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
    json.dump(dict(params=params, theta=th[:7].tolist(), active=active, theta_full=th.tolist()), open(ROOT / "data/model_params.json", "w"))
    g.to_parquet(ROOT / "data/predictions.parquet")
    print("\n".join(md))


def kalshi():
    """Evaluation only: model vs Kalshi's pre-game NHL moneyline (KXNHLGAME) and totals (KXNHLTOTAL) quotes."""
    import sys as _s
    _s.path.insert(0, str(ROOT.parent / "src")); import probs
    g = pd.read_parquet(ROOT / "data/predictions.parquet")
    g["day"] = pd.to_datetime(g.date).dt.strftime("%y%b%d").str.upper()
    k = pd.read_parquet(ROOT.parent / "eda/data/KXNHLGAME.parquet")
    k = k[k.result.isin(["yes", "no"]) & (k.bid > 0) & (k.ask < 1) & (k.ask - k.bid <= 0.05)].copy()
    k["code"] = k.event.str.split("-").str[1]; k["team"] = k.ticker.str.split("-").str[-1]
    fix = {"LA": "LAK", "NJ": "NJD", "SJ": "SJS", "TB": "TBL"}
    k["team"] = k.team.replace(fix)
    rows = []
    for r in k.itertuples():
        day, rest = r.code[:7], r.code[7:]
        z = g[(g.day == day) & ((g.home == r.team) | (g.away == r.team))]
        z = z[[(rest.replace(a, "").replace(h, "") == "") or (a in rest or h in rest) for a, h in zip(z.away, z.home)]]
        if z.empty:
            continue
        x = z.iloc[0]
        pm = x.p_home if x.home == r.team else 1 - x.p_home
        rows.append(dict(game=x.game, season=x.season, team=r.team, model=pm, bid=r.bid, ask=r.ask, mid=(r.bid + r.ask) / 2,
                         won=float(r.result == "yes")))
    d = pd.DataFrame(rows).drop_duplicates(["game", "team"])
    ll = lambda p, y: float(-np.mean(y * np.log(np.clip(p, .01, .99)) + (1 - y) * np.log(1 - np.clip(p, .01, .99))))
    md = [f"# NHL model vs Kalshi moneylines ({len(d)} team-sides, {d.game.nunique()} games)", "",
          f"log-loss: Kalshi mid {ll(d.mid, d.won):.4f} | model {ll(d.model, d.won):.4f}", ""]
    from sklearn.linear_model import LogisticRegression as LR
    lg = lambda q: np.log(np.clip(q, .01, .99) / (1 - np.clip(q, .01, .99)))
    half = d.game.median()
    a, b = d[d.game < half], d[d.game >= half]
    m = LR().fit(np.column_stack([lg(a.mid), lg(a.model)]), a.won)
    md += [f"blend weights [Kalshi, model] fit on first half: {np.round(m.coef_[0], 3).tolist()}; second-half log-loss "
           f"blend {ll(m.predict_proba(np.column_stack([lg(b.mid), lg(b.model)]))[:, 1], b.won):.4f} vs Kalshi {ll(b.mid, b.won):.4f}", ""]
    out = []
    for thr in (0.02, 0.04, 0.06):
        for nm, z in (("1st half", a), ("2nd half", b)):
            bets = []
            for r in z.itertuples():
                c = r.ask + float(probs.kalshi_fee(r.ask))
                if r.model - c >= thr:
                    bets.append((c, r.won - c))
            if bets:
                bb = np.array(bets); out.append(dict(thr=thr, half=nm, bets=len(bb), roi=bb[:, 1].sum() / bb[:, 0].sum()))
    md += ["Buy the side the model likes at the ask (fee incl.):", pd.DataFrame(out).round(3).to_markdown(index=False)]
    (ROOT / "reports/vs_kalshi.md").write_text("\n".join(md))
    print("\n".join(md))


NAMES = {"Anaheim Ducks": "ANA", "Boston Bruins": "BOS", "Buffalo Sabres": "BUF", "Calgary Flames": "CGY",
         "Carolina Hurricanes": "CAR", "Chicago Blackhawks": "CHI", "Colorado Avalanche": "COL", "Columbus Blue Jackets": "CBJ",
         "Dallas Stars": "DAL", "Detroit Red Wings": "DET", "Edmonton Oilers": "EDM", "Florida Panthers": "FLA",
         "Los Angeles Kings": "LAK", "Minnesota Wild": "MIN", "Montréal Canadiens": "MTL", "Montreal Canadiens": "MTL",
         "Nashville Predators": "NSH", "New Jersey Devils": "NJD", "New York Islanders": "NYI", "New York Rangers": "NYR",
         "Ottawa Senators": "OTT", "Philadelphia Flyers": "PHI", "Pittsburgh Penguins": "PIT", "San Jose Sharks": "SJS",
         "Seattle Kraken": "SEA", "St Louis Blues": "STL", "St. Louis Blues": "STL", "Tampa Bay Lightning": "TBL",
         "Toronto Maple Leafs": "TOR", "Utah Hockey Club": "UTA", "Utah Mammoth": "UTA", "Vancouver Canucks": "VAN",
         "Vegas Golden Knights": "VGK", "Washington Capitals": "WSH", "Winnipeg Jets": "WPG", "Arizona Coyotes": "ARI"}


def pinnacle():
    """Model vs Pinnacle pre-game moneylines (no-vig), 2024-25 (fit season) and 2025-26 (HOLD).
    Betting: back the side whose model prob exceeds the Pinnacle implied prob (with vig) by thr, at Pinnacle odds."""
    g = pd.read_parquet(ROOT / "data/predictions.parquet")
    p = pd.read_parquet(ROOT / "data/pinnacle_ml.parquet")
    p["home"], p["away"] = p.home.map(NAMES), p.away.map(NAMES)
    p["date"] = pd.to_datetime(p.commence).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    m = g.merge(p, on=["date", "home", "away"], how="inner", suffixes=("", "_pin"))
    ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
    dec = lambda o: 1 + (o / 100 if o > 0 else 100 / -o)
    md = [f"# NHL model vs Pinnacle closing-ish moneylines ({len(m)} games matched)", ""]
    from sklearn.linear_model import LogisticRegression as LR
    lg = lambda q: np.log(np.clip(q, .01, .99) / (1 - np.clip(q, .01, .99)))
    fitp, hold = m[m.season == 20242025], m[m.season >= 20252026]
    rows = [dict(season=n, games=len(z), pinnacle=ll(z.p_home_pin, z.home_win), model=ll(z.p_home, z.home_win))
            for n, z in (("2024-25 (fit)", fitp), ("2025-26+ (HOLD)", hold)) if len(z)]
    md += ["## Log-loss (lower = better)", pd.DataFrame(rows).round(4).to_markdown(index=False), ""]
    if len(fitp) > 50 and len(hold) > 50:
        lr = LR().fit(np.column_stack([lg(fitp.p_home_pin), lg(fitp.p_home)]), fitp.home_win)
        hb = lr.predict_proba(np.column_stack([lg(hold.p_home_pin), lg(hold.p_home)]))[:, 1]
        md += [f"Blend weights [Pinnacle, model] fit on 2024-25: {np.round(lr.coef_[0], 3).tolist()}; HOLD blend "
               f"{ll(hb, hold.home_win):.4f} vs Pinnacle {ll(hold.p_home_pin, hold.home_win):.4f}", ""]
    out = []
    for thr in (0.02, 0.04, 0.06):
        for n, z in (("2024-25 (fit)", fitp), ("2025-26+ (HOLD)", hold)):
            pnl = []
            for r in z.itertuples():
                for pm, odds, won in ((r.p_home, r.home_ml, r.home_win), (1 - r.p_home, r.away_ml, 1 - r.home_win)):
                    if pm - 1 / dec(odds) >= thr:
                        pnl.append((dec(odds) - 1) if won else -1.0)
            if pnl:
                a = np.array(pnl)
                out.append(dict(thr=thr, period=n, bets=len(a), win=float((a > 0).mean()), roi=float(a.mean()),
                                ci95=f"[{a.mean() - 1.96 * a.std() / np.sqrt(len(a)):+.3f}, {a.mean() + 1.96 * a.std() / np.sqrt(len(a)):+.3f}]"))
    md += ["## Betting at Pinnacle's own prices when model prob - implied prob >= thr", pd.DataFrame(out).round(3).to_markdown(index=False)]
    (ROOT / "reports/vs_pinnacle.md").write_text("\n".join(md))
    print("\n".join(md))


def tune_goalie():
    """Career vs career+form goalie ratings: choose half-life (shots) on 2024-25 NLL; report HOLD."""
    pr = json.load(open(ROOT / "data/model_params.json"))
    th = np.array(pr.get("theta_full", pr["theta"])); act = tuple(pr.get("active", []))
    bnds = [(0.6, 1.6), (0.9, 1.1), (0.85, 1.05), (0.0, 3.0), (0.0, 2.0), (1.0, 1.6), (0.4, 0.6)] + [(-1, 2)] * len(act)
    rows = []
    for hl in (None, 4000, 2000, 1000, 500):
        params = dict(pr["params"], gk_hl=hl)
        g, _ = build(params); g = g.dropna(subset=["h_r_ev_xgf", "a_r_ev_xgf"])
        tr, ho = g[g.season == 20242025], g[g.season >= 20252026]
        r = minimize(nll, th, args=(tr, act), bounds=bnds, method="L-BFGS-B")
        rows.append(dict(goalie_half_life_shots=hl or "career", train=r.fun, hold=nll(r.x, ho, act), goalie_weight=r.x[3]))
        print(rows[-1], flush=True)
    d = pd.DataFrame(rows)
    (ROOT / "reports/goalie_form.md").write_text("# Goalie rating: career vs career+form (EW by shots)\n\n" + d.round(5).to_markdown(index=False))
    best = d.sort_values("train").iloc[0].goalie_half_life_shots
    pr["params"]["gk_hl"] = None if best == "career" else int(best)
    json.dump(pr, open(ROOT / "data/model_params.json", "w"))
    print("chosen on TRAIN:", best)


def ablate():
    """Base model vs base + each extra feature: fit on 2024-25, score regulation-score NLL on HOLD (2025-26+)."""
    pr = json.load(open(ROOT / "data/model_params.json"))
    g, s = build(pr["params"])
    g = g.dropna(subset=["h_r_ev_xgf", "a_r_ev_xgf"])
    tr, ho = g[g.season == 20242025], g[g.season >= 20252026]
    th0 = np.array(pr["theta"])
    bnds = [(0.6, 1.6), (0.95, 1.15), (0.85, 1.05), (0.0, 3.0), (0.0, 2.0), (1.0, 1.6), (0.4, 0.6)]
    rows, active = [], []
    base = minimize(nll, th0, args=(tr, ()), bounds=bnds, method="L-BFGS-B")
    cur_hold = nll(base.x, ho, ())
    rows.append(dict(step="base", train=base.fun, hold=cur_hold, kept=True))
    best_x = base.x
    for f in EXTRA:
        act = active + [f]
        x0 = np.r_[best_x[:7], [0.05] * len(act)]
        r = minimize(nll, x0, args=(tr, tuple(act)), bounds=bnds + [(-1, 2)] * len(act), method="L-BFGS-B")
        h = nll(r.x, ho, tuple(act))
        keep = r.fun < rows[-1]["train"] - 1e-4                # decided on TRAIN improvement only
        rows.append(dict(step=f"+{f}", train=r.fun, hold=h, kept=keep, beta=round(float(r.x[-1]), 3)))
        if keep:
            active, best_x = act, r.x
    out = pd.DataFrame(rows)
    (ROOT / "reports/ablation.md").write_text("# NHL extra-feature ablation (fit 2024-25, HOLD = 2025-26+; NLL of regulation score)\n\n"
                                              + out.round(5).to_markdown(index=False))
    json.dump(dict(pr, active=active, theta_full=best_x.tolist()), open(ROOT / "data/model_params.json", "w"))
    print(out.round(5).to_string(index=False))


if __name__ == "__main__":
    {"fit": fit, "ablate": ablate, "kalshi": kalshi, "pinnacle": pinnacle, "tune_goalie": tune_goalie}[sys.argv[1]]()
