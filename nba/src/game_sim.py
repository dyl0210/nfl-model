"""Full single-game simulation -> every Kalshi market on that game, sorted by disagreement.

Game script: home margin ~ N(spread, 12.5), total ~ N(total, 17) (Pinnacle numbers passed in).
Players: tonight's rotation = players who played for the team recently and are not listed Out (ESPN).
Minutes: recent-8 average rescaled so each team sums to 240, x league blowout factor (by margin) for 28+ min
players; bench absorbs the difference. Per-minute rates: season, shrunk (100 min) toward the league rate, then each
team's points are scaled so the expected team score matches the Pinnacle-implied score.
Counts: negative binomial with the dispersion tuned in props_v3 / stocks_v2. Kalshi overs are slightly overpriced
league-wide, so treat any single disagreement with care -- this is a screen, not a bet list.
  python3 nba/src/game_sim.py TORSAS SA TOR --spread 15 --total 214
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from parlay_sim import blowout_table, player_games, BINS  # noqa: E402
from stocks_model import norm as nname  # noqa: E402

KAPI = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = {"KXNBAPTS": "pts", "KXNBAREB": "reb", "KXNBAAST": "ast", "KXNBA3PT": "tpm", "KXNBAPRA": "pra",
          "KXNBASTL": "stl", "KXNBABLK": "blk"}
R = {"pts": 5, "reb": 10, "ast": 10, "tpm": 5, "pra": 10, "stl": 8, "blk": 4}


def j(url):
    import time
    for k in range(8):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(2 * (k + 1))
    return {}


def outs(teams):
    d = j("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries")
    o = set()
    for tm in d.get("injuries", []):
        for i in tm.get("injuries", []):
            c = ((i.get("shortComment") or "") + " " + (i.get("status") or "")).lower()
            if i.get("status") == "Out" and "questionable" not in c and "probable" not in c and "expected to play" not in c:
                o.add(nname(i["athlete"]["displayName"]))
            if "ruled out" in c:
                o.add(nname(i["athlete"]["displayName"]))
    return o


def main(code, home, away, spread, total, N=40000, extra_out=()):
    b = player_games(); b["key"] = b.player.map(nname)
    b["pra"] = b.pts + b.reb + b.ast
    out = outs((home, away)) | {nname(x) for x in extra_out}
    lg = {s: b[s].sum() / b["min"].sum() for s in R}
    tab = blowout_table(b)
    rng = np.random.default_rng(5)
    margin = rng.normal(spread, 12.5, N); tot = rng.normal(total, 17, N)
    exp_pts = {home: (total + spread) / 2, away: (total - spread) / 2}
    sims, info = {}, []
    for team, sgn in ((home, 1), (away, -1)):
        tb = b[b.team == team].sort_values("date")
        last_games = tb.game.drop_duplicates().tail(8)
        rot = tb[tb.game.isin(last_games)].groupby(["player", "key"])["min"].mean().reset_index()
        # absent rotation minutes (Out players who played recently) -> 0.5 redistributed by share (as in stocks_v2), cap 38
        absent = float(rot[rot.key.isin(out)]["min"].sum())
        rot = rot[~rot.key.isin(out) & (rot["min"] >= 8)].copy()
        rot["min"] = np.minimum(rot["min"] + 0.5 * absent * rot["min"] / rot["min"].sum(), 38.0)
        season = tb.groupby("key")[["min"] + list(R)].sum()
        m = sgn * margin
        bi = np.digitize(np.abs(m), BINS[1:-1])
        star_ratio = np.array(tab[0])[bi]
        team_min = {}
        for r in rot.itertuples():
            team_min[r.key] = np.full(N, r.min) * (star_ratio if r.min >= 28 else 1.0)
        tot_min = sum(team_min.values()); adj = 240 / tot_min
        bench = [k for k in team_min if rot.set_index("key").loc[k, "min"] < 28]
        for k in team_min:
            if k in bench:   # bench absorbs the minutes stars lose
                team_min[k] = team_min[k] * adj ** 1.0 if adj.mean() > 1 else team_min[k]
        rates = {}
        for r in rot.itertuples():
            s = season.loc[r.key] if r.key in season.index else None
            rates[r.key] = {st: ((s[st] if s is not None else 0) + 100 * lg[st]) / ((s["min"] if s is not None else 0) + 100) for st in R}
        # scale points (and PRA's points part) so team expectation matches the market-implied team score
        e_pts = sum(rates[k]["pts"] * team_min[k].mean() for k in team_min)
        scale_pts = exp_pts[team] / e_pts
        team_scale = (tot / total) * (1 + sgn * (margin - spread) / (2 * exp_pts[team]))   # game-level noise shared by teammates
        for k, mins in team_min.items():
            nm = rot.set_index("key").loc[k, "player"]
            res = {}
            for st in R:
                mu = rates[k][st] * mins * (scale_pts * team_scale if st == "pts" else 1.0)
                if st == "pra":
                    mu = (rates[k]["pts"] * scale_pts * team_scale + rates[k]["reb"] + rates[k]["ast"]) * mins
                if st in ("stl", "blk"):
                    rr = R[st]; res[st] = rng.negative_binomial(rr, rr / (rr + np.clip(mu, 0.01, None)))
                else:   # Poisson-lognormal, spread fitted league-wide on 24+ min players (parlay_sim): s ~ 0.26
                    res[st] = rng.poisson(np.clip(mu, 0.01, None) * np.exp(0.26 * rng.standard_normal(N) - 0.26 ** 2 / 2))
            sims[k] = (nm, res)
            info.append(dict(team=team, player=nm, proj_min=round(float(mins.mean()), 1), pts=round(float(res["pts"].mean()), 1),
                             reb=round(float(res["reb"].mean()), 1), ast=round(float(res["ast"].mean()), 1), tpm=round(float(res["tpm"].mean()), 2)))
    rows = []
    for series, st in SERIES.items():
        for mk in j(f"{KAPI}/markets?series_ticker={series}&status=open&limit=1000").get("markets", []):
            if code not in mk["event_ticker"]:
                continue
            sub = mk.get("yes_sub_title") or ""
            if ":" not in sub:
                continue
            nm, line = sub.split(":", 1)
            k = nname(nm)
            try:
                kk = int(line.strip().rstrip("+"))
            except ValueError:
                continue
            bid, ask = float(mk.get("yes_bid_dollars") or 0), float(mk.get("yes_ask_dollars") or 0)
            if not (0 < bid < ask < 1) or k not in sims:
                continue
            p = float((sims[k][1][st] >= kk).mean())
            ey = p - ask - float(probs.kalshi_fee(ask)); en = (1 - p) - (1 - bid) - float(probs.kalshi_fee(1 - bid))
            rows.append(dict(market=f"{sims[k][0]} {st} {kk}+", model=round(p, 3), bid=bid, ask=ask, spread=round(ask - bid, 2),
                             edge_yes=round(ey, 3), edge_no=round(en, 3), vol=float(mk.get("volume_fp") or 0)))
    # game lines
    for mk in j(f"{KAPI}/markets?series_ticker=KXNBAGAME&status=open&limit=1000").get("markets", []):
        if code in mk["event_ticker"]:
            tm = mk["ticker"].split("-")[-1]; p = float(np.mean(margin > 0)) if tm.startswith(home[:2]) else float(np.mean(margin < 0))
            bid, ask = float(mk.get("yes_bid_dollars") or 0), float(mk.get("yes_ask_dollars") or 0)
            rows.append(dict(market=f"ML {tm}", model=round(p, 3), bid=bid, ask=ask, spread=round(ask - bid, 2),
                             edge_yes=round(p - ask - float(probs.kalshi_fee(ask)), 3), edge_no=round((1 - p) - (1 - bid) - float(probs.kalshi_fee(1 - bid)), 3),
                             vol=float(mk.get("volume_fp") or 0)))
    for series in ("KXNBASPREAD", "KXNBATOTAL"):
        for mk in j(f"{KAPI}/markets?series_ticker={series}&status=open&limit=1000").get("markets", []):
            if code not in mk["event_ticker"] or mk.get("floor_strike") is None:
                continue
            fl = float(mk["floor_strike"]); sub = mk.get("yes_sub_title") or ""
            if series == "KXNBATOTAL":
                p = float(np.mean(tot > fl)); lab = f"Total over {fl}"
            else:
                is_home = any(w in sub for w in ("San Antonio", home)) or mk["ticker"].split("-")[-1].startswith(home[:2])
                p = float(np.mean((margin if is_home else -margin) > fl)); lab = f"{'SA' if is_home else away} by over {fl}"
            bid, ask = float(mk.get("yes_bid_dollars") or 0), float(mk.get("yes_ask_dollars") or 0)
            if not (0 < bid < ask < 1):
                continue
            rows.append(dict(market=lab, model=round(p, 3), bid=bid, ask=ask, spread=round(ask - bid, 2),
                             edge_yes=round(p - ask - float(probs.kalshi_fee(ask)), 3), edge_no=round((1 - p) - (1 - bid) - float(probs.kalshi_fee(1 - bid)), 3),
                             vol=float(mk.get("volume_fp") or 0)))
    d = pd.DataFrame(rows); d["best"] = d[["edge_yes", "edge_no"]].max(axis=1)
    d["side"] = np.where(d.edge_yes >= d.edge_no, "YES", "NO")
    pd.set_option("display.width", 220)
    print(pd.DataFrame(info).sort_values(["team", "proj_min"], ascending=[True, False]).to_string(index=False))
    print(f"\nP(home wins) {np.mean(margin > 0):.3f} | home by 20+ {np.mean(margin >= 20):.3f} | outs: {sorted(out & set(b[b.team.isin([home, away])].key))}")
    print(d.sort_values("best", ascending=False).head(25).to_string(index=False))
    (ROOT / "paper").mkdir(exist_ok=True)
    d.to_csv(ROOT / f"paper/game_sim_{code}.csv", index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("code"); ap.add_argument("home"); ap.add_argument("away")
    ap.add_argument("--spread", type=float, required=True); ap.add_argument("--total", type=float, required=True)
    ap.add_argument("--out", nargs="*", default=[])
    a = ap.parse_args(); main(a.code, a.home, a.away, a.spread, a.total, extra_out=a.out)
