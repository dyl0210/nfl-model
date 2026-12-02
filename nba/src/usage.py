"""Usage redistribution: when a rotation player is out, who absorbs his shots / assists / rebounds?

From every 2026-27 box score: a team's "missing share" of stat s in a game = the season share of s held by regulars
(avg 20+ min over the team's previous games) who did not play. Each teammate who did play gets
    expected count = base_rate x minutes x (1 + gamma_s x missing_share_s x w_i),
    w_i = (player's own pre-game share of s) / (average share of the players who played)
so high-usage players absorb more of a missing scorer's shots, high-assist players more of a missing passer's
assists. gamma_s is fitted by least squares on player-games before Nov 16 (DEV); HOLD (after) is scored once by
Poisson log-likelihood against gamma = 0 (minutes-only redistribution, the old game_sim).
  python3 nba/src/usage.py fit      -> nba/data/usage_params.json + nba/reports/usage.md
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(ROOT.parent / "src"))
from stocks_model import SPLIT  # noqa: E402

STATS = ("pts", "ast", "reb", "tpm")


def frame():
    b = pd.read_parquet(ROOT / "data/box.parquet")
    b = b.sort_values("date").copy()
    b["played"] = (~b.dnp) & (b["min"] > 0)
    for c in ("min",) + STATS:
        b[c] = b[c].fillna(0.0)
    p = b[b.played].copy()
    # pre-game cumulative per player (season, this team)
    g = p.groupby(["team", "player"])
    for c in ("min",) + STATS:
        p[f"pre_{c}"] = g[c].cumsum() - p[c]
    p["pre_gp"] = g.cumcount()
    games = p[["game", "team", "date"]].drop_duplicates().sort_values("date")
    rows = []
    for team, tg in games.groupby("team"):
        tp = p[p.team == team]
        glist = tg.game.tolist()
        for i, gm in enumerate(glist):
            if i < 4:
                continue
            prev = tp[tp.game.isin(glist[:i])]
            tot = prev.groupby("player")[["min"] + list(STATS)].sum()
            gpn = prev.groupby("player").game.nunique()
            reg = tot[(tot["min"] / gpn >= 20) & (gpn >= 3)]
            team_tot = tot[list(STATS)].sum()
            now = tp[tp.game == gm]
            absent = reg[~reg.index.isin(now.player)]
            miss = {s: float(absent[s].sum() / team_tot[s]) if team_tot[s] > 0 else 0.0 for s in STATS}
            for r in now.itertuples():
                if r.player not in tot.index or tot.loc[r.player, "min"] < 60:
                    continue
                row = dict(game=gm, date=r.date, team=team, player=r.player, min=r.min)
                for s in STATS:
                    row[s] = getattr(r, s)
                    row[f"rate_{s}"] = tot.loc[r.player, s] / tot.loc[r.player, "min"]
                    row[f"share_{s}"] = tot.loc[r.player, s] / team_tot[s] if team_tot[s] > 0 else 0.0
                    row[f"miss_{s}"] = miss[s]
                rows.append(row)
    d = pd.DataFrame(rows)
    for s in STATS:
        avg_share = d.groupby("game_team" if False else ["game", "team"])[f"share_{s}"].transform("mean")
        d[f"w_{s}"] = (d[f"share_{s}"] / avg_share.replace(0, np.nan)).fillna(1.0).clip(0, 4)
    return d


def nll(gamma, z, s):
    mu = np.clip(z[f"rate_{s}"] * z["min"] * (1 + gamma * z[f"miss_{s}"] * z[f"w_{s}"]), 1e-3, None)
    y = z[s].values
    return float(np.mean(mu - y * np.log(mu)))


def fit():
    d = frame()
    dev, hold = d[d.date < SPLIT], d[d.date >= SPLIT]
    out, rows = {}, []
    for s in STATS:
        r = minimize_scalar(lambda gm: nll(gm, dev, s), bounds=(0, 6), method="bounded")
        g = float(r.x); out[s] = g
        aff_d, aff_h = dev[dev[f"miss_{s}"] > 0.05], hold[hold[f"miss_{s}"] > 0.05]
        rows.append(dict(stat=s, gamma=round(g, 3), dev_games_with_absence=int(aff_d.game.nunique()),
                         hold_nll_gamma=nll(g, aff_h, s), hold_nll_zero=nll(0.0, aff_h, s),
                         hold_improves=nll(g, aff_h, s) < nll(0.0, aff_h, s)))
    json.dump(out, open(ROOT / "data/usage_params.json", "w"))
    t = pd.DataFrame(rows)
    ex = ("Example: a team missing 25% of its points; a teammate with twice the average scoring share (w=2) "
          f"gets his per-minute scoring x{1 + out['pts'] * 0.25 * 2:.2f}, an average teammate x{1 + out['pts'] * 0.25:.2f}.")
    md = ["# Usage redistribution when regulars sit (fit DEV < Nov 16, scored on HOLD)", "",
          f"{len(d):,} player-games; {int((d.miss_pts > 0.05).sum()):,} with a regular missing (>5% of team points).", "",
          t.round(4).to_markdown(index=False), "", ex]
    (ROOT / "reports/usage.md").write_text("\n".join(md)); print("\n".join(md))


def adjust(rates, shares, missing, params=None):
    """rates: {player: {stat: per-minute}}, shares: {player: {stat: season share}}, missing: {stat: missing share}."""
    params = params or json.load(open(ROOT / "data/usage_params.json"))
    out = {}
    for s in STATS:
        avg = np.mean([shares[p].get(s, 0) for p in shares]) or 1e-9
        for p in rates:
            w = min(shares[p].get(s, 0) / avg, 4)
            out.setdefault(p, dict(rates[p]))[s] = rates[p][s] * (1 + params.get(s, 0) * missing.get(s, 0) * w)
    return out


if __name__ == "__main__":
    fit()
