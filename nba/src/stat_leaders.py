"""Kalshi NBA season stat-leader markets (KXNBASTATLEADER: PPG, RPG, APG, SPG, BPG, 3PM per game) vs a
hierarchical (shrinkage) season simulation.

Per player & stat:
  rate/min  ~ Gamma posterior: (season total + K * prior) / (season minutes + K), prior = per-minute mean of players in
              the same minutes-per-game tier (pulls hot starts toward their peer group; K tuned on held-out games)
  minutes   = mean of last 10 played games
  games     = each remaining team game played with prob p_play (season play rate shrunk toward 0.85)
  final avg = (so far + simulated rest) / games played, rounded to 0.1 as the league reports it
  qualified = at least MIN_GP games (league minimum, 70% of 82)
Leader per simulated season = highest qualified average (ties split, as Kalshi pays $1/N).
  python3 nba/src/stat_leaders.py tune     # choose K per stat on first-8-games -> rest-of-season
  python3 nba/src/stat_leaders.py board
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from stocks_model import norm as nname  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
STATS = {"PPG": "pts", "RPG": "reb", "APG": "ast", "SPG": "stl", "BPG": "blk", "3PM": "tpm"}
MIN_GP, NSIM = 58, 20000
INJ_HAZ, INJ_MEAN, DRIFT_SD = 0.025, 5.0, 0.08    # multi-game injuries; season-level rate drift (role/form/trades)
TIERS = [0, 16, 24, 30, 48]


def load():
    b = pd.read_parquet(ROOT / "data/box.parquet")
    b = b[(~b.dnp) & (b["min"] > 0)].sort_values("date").copy()
    b["tier"] = pd.cut(b.groupby("player")["min"].transform("mean"), TIERS, labels=False)
    return b


def tier_prior(b, stat):
    return (b.groupby("tier")[stat].sum() / b.groupby("tier")["min"].sum()).to_dict()


PRIOR_MIN = 500          # need this many 2025-26 minutes to use a player's own last-season rate as his prior


def player_prior(players, tiers, b, stat):
    """Last-season per-minute rate (2025-26) when he played >= PRIOR_MIN minutes, else this season's tier mean."""
    f = ROOT / "data/prior_2526.parquet"
    last = pd.read_parquet(f) if f.exists() else pd.DataFrame()
    last = last[last["min"] >= PRIOR_MIN] if len(last) else last
    lk = {nname(i): r[stat] / r["min"] for i, r in last.iterrows()} if len(last) else {}
    tp = tier_prior(b, stat)
    return np.array([lk.get(nname(p), tp.get(t, np.nan)) for p, t in zip(players, tiers)])


def tune():
    b = load()
    out = {}
    for lab, stat in STATS.items():
        b["n"] = b.groupby("player").cumcount()
        first, rest = b[b.n < 8], b[b.n >= 8]
        f = first.groupby("player").agg(s=(stat, "sum"), m=("min", "sum"), tier=("tier", "first"))
        r = rest.groupby("player").agg(s2=(stat, "sum"), m2=("min", "sum"))
        x = f.join(r, how="inner"); x = x[(x.m2 >= 100) & (x.m >= 100)]
        x["prior"] = player_prior(x.index, x.tier, first, stat)
        actual = x.s2 / x.m2
        res = {}
        for K in (0, 25, 50, 100, 200, 400, 800, 1600):
            pred = (x.s + K * x.prior) / (x.m + K)
            res[K] = float(np.sqrt(np.average((pred - actual) ** 2, weights=x.m2)))
        best = min(res, key=res.get)
        out[lab] = best
        print(f"{lab}: players {len(x)}  RMSE per-36 raw {res[0] * 36:.3f}  best K={best} {res[best] * 36:.3f}  "
              + " ".join(f"{k}:{v * 36:.3f}" for k, v in res.items()))
    json.dump(out, open(ROOT / "data/leader_shrink.json", "w"))


def kalshi():
    ms, cur = [], ""
    for _ in range(4):
        for a in range(6):
            try:
                d = json.load(urllib.request.urlopen(f"{API}/markets?series_ticker=KXNBASTATLEADER&status=open&limit=1000"
                                                     + (f"&cursor={cur}" if cur else ""), timeout=30)); break
            except Exception:
                time.sleep(4 * (a + 1)); d = {}
        ms += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    return ms


def board():
    b = load()
    K = json.load(open(ROOT / "data/leader_shrink.json"))
    sched = pd.read_parquet(ROOT / "data/schedule.parquet")
    rem = sched[sched.hs.isna() & (sched.home != "TBD")]
    rem_n = pd.concat([rem.home, rem.away]).value_counts().to_dict()
    tg = pd.concat([sched[sched.hs.notna()].home, sched[sched.hs.notna()].away]).value_counts().to_dict()
    g = b.groupby("player").agg(team=("team", "last"), gp=("game", "nunique"), mins=("min", "sum"), tier=("tier", "first"),
                                **{s: (s, "sum") for s in STATS.values()})
    g["min_pg"] = b.groupby("player")["min"].apply(lambda x: x.tail(10).mean())
    g["team_gp"] = g.team.map(tg); g["left"] = g.team.map(rem_n).fillna(0).astype(int)
    g["p_play"] = (g.gp + 0.85 * 10) / (g.team_gp + 10)
    g = g[(g.gp + g.left >= MIN_GP) & (g.min_pg >= 12)]
    rng = np.random.default_rng(3)
    # games played: routine rest/minor absences (binomial on p_play) AND multi-game injuries (hazard + geometric length)
    L = int(g.left.max())
    out_left = np.zeros((NSIM, len(g)), int)
    avail = np.zeros((NSIM, len(g)), int)
    for k_ in range(L):
        hurt = (out_left == 0) & (rng.random((NSIM, len(g))) < INJ_HAZ)
        out_left = np.where(hurt, 1 + rng.geometric(1 / INJ_MEAN, (NSIM, len(g))), out_left)
        ok = (out_left == 0) & (k_ < g.left.values[None, :]) & (rng.random((NSIM, len(g))) < np.minimum(1, g.p_play.values / (1 - INJ_HAZ * INJ_MEAN * 0.5)))
        avail += ok
        out_left = np.maximum(out_left - 1, 0)
    played = avail
    gp_final = g.gp.values + played
    qual = gp_final >= MIN_GP
    ms = kalshi()
    rows = []
    for lab, stat in STATS.items():
        k = K[lab]
        shape = g[stat].values + k * player_prior(g.index, g.tier, b, stat)
        rate_post = rng.gamma(shape[None, :].repeat(NSIM, 0), 1.0 / (g.mins.values + k))
        drift = np.exp(rng.normal(-DRIFT_SD ** 2 / 2, DRIFT_SD, (NSIM, len(g))))
        exp_rest = rate_post * drift * g.min_pg.values * played
        rest = rng.poisson(exp_rest)
        avg = np.round((g[stat].values + rest) / gp_final, 1)
        avg = np.where(qual, avg, -1)
        top = avg.max(1, keepdims=True)
        lead = (avg == top) & (avg >= 0)
        share = lead / lead.sum(1, keepdims=True)
        p_lead = share.mean(0)
        pl = dict(zip(g.index.map(nname), p_lead))
        cur_avg = dict(zip(g.index.map(nname), (g[stat] / g.gp).round(1)))
        for m in ms:
            if m["event_ticker"].split("-")[1] != f"27{lab}":
                continue
            key = nname(m.get("yes_sub_title"))
            bid, ask = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
            p = pl.get(key, 0.0)
            ey = p - ask - float(probs.kalshi_fee(ask)) if 0 < ask < 1 else np.nan
            en = (1 - p) - (1 - bid) - float(probs.kalshi_fee(1 - bid)) if 0 < bid < 1 else np.nan
            rows.append(dict(stat=lab, player=m.get("yes_sub_title"), now=cur_avg.get(key), model=round(p, 3), bid=bid, ask=ask,
                             spread=round(ask - bid, 2), edge_yes=round(ey, 3), edge_no=round(en, 3),
                             vol=int(float(m.get("volume_fp") or 0)), in_model=key in pl))
        print(f"\n{lab} leader, model top 5:", sorted(((round(v, 3), k) for k, v in pl.items()), reverse=True)[:5])
    d = pd.DataFrame(rows)
    d["best"] = np.where(d.edge_yes.fillna(-9) >= d.edge_no.fillna(-9), "YES", "NO")
    d["edge"] = d[["edge_yes", "edge_no"]].max(axis=1)
    d = d.sort_values("edge", ascending=False)
    (ROOT / "paper").mkdir(exist_ok=True)
    d.to_csv(ROOT / "paper/stat_leaders_board.csv", index=False)
    pd.set_option("display.width", 200)
    print("\nedges (spread <= 10c):")
    print(d[(d.spread <= 0.10) & d.in_model].head(20).drop(columns=["in_model"]).to_string(index=False))


if __name__ == "__main__":
    {"tune": tune, "board": board}[sys.argv[1]]()
