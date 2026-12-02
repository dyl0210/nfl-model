"""Same-game parlay pricer for NBA player props (points + threes, etc.).

Idea: the marginal probability of each leg is best taken from the market (Kalshi pre-tip price, already sharp);
what books misprice is the DEPENDENCE between legs. So:
  1. Dependence model fitted on the whole league (players averaging 24+ min): each player-game count
     X ~ Poisson(m * exp(s*Z - s^2/2)), with m = leave-one-out per-minute rate x minutes and (Z_pts, Z_3pm)
     bivariate normal with correlation rho -> s_pts, s_3pm, rho by method of moments.
  2. Minutes: recent minutes x league blowout factor by final margin, margin ~ N(spread, 12.5).
  3. Anchor: the player's mean points / threes are solved so each leg's marginal matches the market price
     (or the model's own mean if no market), then the joint probability comes from the shared simulation.
  4. Validation: every same-player same-game pair of Kalshi PTS and 3PT markets this season -> predicted joint
     P(pts >= a AND 3pm <= b) vs reality, versus the independence assumption P(a) * P(b).
  python3 nba/src/parlay_sim.py fit                 -> nba/data/parlay_dep.json + validation report
  python3 nba/src/parlay_sim.py price "Victor Wembanyama" 25 4 --spread 15 --p_pts 0.715 --p_3under 0.935
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
from stocks_model import norm as nname  # noqa: E402

BINS = [0, 5, 10, 15, 20, 25, 30, 99]


def player_games():
    b = pd.read_parquet(ROOT / "data/box.parquet")
    b = b[~b.dnp & (b["min"] > 0)].copy()
    tp = b.groupby(["game", "team"]).pts.sum().reset_index()
    m = tp.merge(tp, on="game", suffixes=("", "_o")); m = m[m.team != m.team_o]; m["margin"] = m.pts - m.pts_o
    return b.merge(m[["game", "team", "margin"]], on=["game", "team"])


def blowout_table(b):
    avg = b.groupby("player")["min"].transform("mean")
    s = b[avg >= 30].copy(); s["ratio"] = s["min"] / avg[avg >= 30]
    s["bin"] = pd.cut(s.margin.abs(), BINS, right=False)
    t = s.groupby("bin", observed=True).ratio.agg(["mean", "std"])
    return t["mean"].values, t["std"].values


def fit_dependence(b):
    avg = b.groupby("player")["min"].transform("mean")
    x = b[(avg >= 24)].copy()
    g = x.groupby("player")
    for c in ("pts", "tpm", "min"):
        x[f"tot_{c}"] = g[c].transform("sum")
    x["n"] = g["min"].transform("size")
    x = x[x.n >= 8]
    # leave-one-out expected counts
    x["m_p"] = (x.tot_pts - x.pts) / (x.tot_min - x["min"]) * x["min"]
    x["m_t"] = (x.tot_tpm - x.tpm) / (x.tot_min - x["min"]) * x["min"]
    x = x[(x.m_p > 0) & (x.m_t > 0.2)]
    def sig2(y, m):
        return float(np.log(1 + max(((y - m) ** 2 - m).sum(), 1e-6) / (m ** 2).sum()))
    sp2, st2 = sig2(x.pts, x.m_p), sig2(x.tpm, x.m_t)
    cov = ((x.pts - x.m_p) * (x.tpm - x.m_t)).sum() / (x.m_p * x.m_t).sum()
    rho = float(np.log(1 + cov) / np.sqrt(sp2 * st2))
    return dict(s_pts=float(np.sqrt(sp2)), s_3pm=float(np.sqrt(st2)), rho=float(np.clip(rho, -0.95, 0.95)), n=int(len(x)))


def simulate(mu_p, mu_t, dep, mins, rng):
    """mu_* are per-minute rates; mins is an array of simulated minutes. Returns (pts, 3pm) arrays."""
    N = len(mins)
    z1 = rng.standard_normal(N); z2 = dep["rho"] * z1 + np.sqrt(1 - dep["rho"] ** 2) * rng.standard_normal(N)
    lp = mu_p * mins * np.exp(dep["s_pts"] * z1 - dep["s_pts"] ** 2 / 2)
    lt = mu_t * mins * np.exp(dep["s_3pm"] * z2 - dep["s_3pm"] ** 2 / 2)
    return rng.poisson(lp), rng.poisson(lt)


def minutes(base, spread, tab, N, rng, sd=12.5):
    mean_r, sd_r = tab
    margin = rng.normal(spread, sd, N)
    i = np.digitize(np.abs(margin), BINS[1:-1])
    mins = np.clip(base * rng.normal(np.array(mean_r)[i], np.array(sd_r)[i]), 8, 44)
    return np.where(rng.random(N) < 0.015, rng.uniform(5, 20, N), mins), margin


def price(player, a, bmax, spread, p_pts=None, p_3under=None, base_min=None, usage=1.0, N=200000, seed=1):
    b = player_games(); dep = json.load(open(ROOT / "data/parlay_dep.json")); tab = blowout_table(b)
    w = b[b.player.map(nname) == nname(player)].sort_values("date")
    if w.empty:
        raise SystemExit(f"no games for {player}")
    rng = np.random.default_rng(seed)
    base = base_min or float(w["min"].tail(8).mean())
    mins, margin = minutes(base, spread, tab, N, rng)
    rp, rt = w.pts.sum() / w["min"].sum() * usage, w.tpm.sum() / w["min"].sum()
    z_seed = rng.integers(0, 2 ** 31)
    def sim(rp_, rt_):
        return simulate(rp_, rt_, dep, mins, np.random.default_rng(z_seed))
    if p_pts is not None:       # anchor the points marginal to the market
        rp = brentq(lambda r: (sim(r, rt)[0] >= a).mean() - p_pts, rp * 0.3, rp * 2.5, xtol=1e-4)
    if p_3under is not None:
        rt = brentq(lambda r: (sim(rp, r)[1] <= bmax).mean() - p_3under, rt * 0.2, rt * 3, xtol=1e-5)
    pts, tpm = sim(rp, rt)
    pa, pb, both = (pts >= a).mean(), (tpm <= bmax).mean(), ((pts >= a) & (tpm <= bmax)).mean()
    return dict(player=player, base_min=round(base, 1), mean_min=round(mins.mean(), 1), p_pts=round(pa, 3), p_3under=round(pb, 3),
                joint=round(both, 4), independent=round(pa * pb, 4), corr_lift=round(both - pa * pb, 4),
                fair_decimal=round(1 / both, 3), fair_american=int(-100 * both / (1 - both)) if both > .5 else int(100 * (1 - both) / both),
                blowout20=round(float(np.mean(margin >= 20)), 3), dep=dep)


def validate(dep):
    """Every Kalshi PTS a+ / 3PT (b+1)+ pair for the same player-game: predicted joint P(pts>=a & 3pm<=b) from the
    market marginals + fitted dependence, vs independence, vs what happened."""
    P = pd.read_parquet(ROOT / "data/props_v3_pts_kalshi.parquet"); T = pd.read_parquet(ROOT / "data/props_v3_tpm_kalshi.parquet")
    P = P[["key", "day", "k", "mid", "won", "event"]]; T = T[["key", "day", "k", "mid", "won"]]
    x = P.merge(T, on=["key", "day"], suffixes=("_p", "_t"))
    x = x[(x.mid_p.between(0.1, 0.9)) & (x.mid_t.between(0.03, 0.6))]
    rng = np.random.default_rng(3); N = 20000
    preds = []
    for r in x.itertuples():
        # generic player: 32 min, solve per-minute rates to hit the two market marginals, then joint
        mins = np.full(N, 32.0)
        z1 = rng.standard_normal(N); z2 = dep["rho"] * z1 + np.sqrt(1 - dep["rho"] ** 2) * rng.standard_normal(N)
        u = rng.random((2, N))
        def pts_draw(rp):
            lam = rp * mins * np.exp(dep["s_pts"] * z1 - dep["s_pts"] ** 2 / 2)
            return np.random.default_rng(7).poisson(lam)
        def tpm_draw(rt):
            lam = rt * mins * np.exp(dep["s_3pm"] * z2 - dep["s_3pm"] ** 2 / 2)
            return np.random.default_rng(8).poisson(lam)
        try:
            rp = brentq(lambda q: (pts_draw(q) >= r.k_p).mean() - r.mid_p, 0.05, 3.0, xtol=1e-4)
            rt = brentq(lambda q: (tpm_draw(q) >= r.k_t).mean() - r.mid_t, 0.001, 0.6, xtol=1e-5)
        except ValueError:
            continue
        a_, b_ = pts_draw(rp) >= r.k_p, tpm_draw(rt) < r.k_t        # pts >= a AND 3pm <= k_t - 1
        preds.append(dict(model=float((a_ & b_).mean()), indep=float(r.mid_p * (1 - r.mid_t)),
                          won=int(r.won_p == 1 and r.won_t == 0), event=r.event))
    v = pd.DataFrame(preds)
    ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
    v["bin"] = pd.cut(v.model, [0, .2, .4, .5, .6, .7, .8, 1])
    cal = v.groupby("bin", observed=True).agg(n=("won", "size"), model=("model", "mean"), indep=("indep", "mean"), actual=("won", "mean"))
    return v, ll(v.model, v.won), ll(v.indep, v.won), cal


def fit():
    b = player_games()
    dep = fit_dependence(b)
    json.dump(dep, open(ROOT / "data/parlay_dep.json", "w"))
    print("dependence:", dep)
    v, llm, lli, cal = validate(dep)
    md = ["# Same-game parlay (points >= a AND threes <= b): correlation model vs independence", "",
          f"League dependence fit on {dep['n']:,} player-games: points spread s={dep['s_pts']:.3f}, threes s={dep['s_3pm']:.3f}, "
          f"correlation of shooting nights rho={dep['rho']:.3f}", "",
          f"Validated on {len(v):,} Kalshi same-player same-game PTS/3PT pairs (marginals = Kalshi mids):",
          f"log-loss: correlation model {llm:.4f} | independence {lli:.4f}", "", cal.round(3).to_markdown(), ""]
    (ROOT / "reports/parlay_sim.md").write_text("\n".join(md)); print("\n".join(md))


if __name__ == "__main__":
    if sys.argv[1] == "fit":
        fit()
    else:
        ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("player"); ap.add_argument("a", type=int); ap.add_argument("b", type=int)
        ap.add_argument("--spread", type=float, default=0); ap.add_argument("--p_pts", type=float); ap.add_argument("--p_3under", type=float)
        ap.add_argument("--base_min", type=float); ap.add_argument("--usage", type=float, default=1.0)
        a = ap.parse_args()
        print(json.dumps(price(a.player, a.a, a.b, a.spread, a.p_pts, a.p_3under, a.base_min, a.usage), indent=1))
