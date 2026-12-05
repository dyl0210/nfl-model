"""Kalshi player-prop edges from a projections file (e.g. numbers you read off Unabated).

  python3 src/kalshi_props.py rush projections/unabated_rush_2026-11-29.csv
  python3 src/kalshi_props.py pass projections/unabated_pass_2026-11-29.csv

Projection CSV columns: player, yds, [rushes], pos (RB/QB/WR...).
Kalshi prices come from Kalshi's public market data (no login). For every Kalshi
"X+ yards" market of a projected player, we compute P(yards >= X) and the edge after
Kalshi's taker fee for buying YES or NO at the current ask.

Distributions (mean = the projection; only the SHAPE comes from data):
  RB rushing: NegBin carries (mean = projected rushes, var/mean 2.5 — fitted in
              props_sim calibration) x bootstrap of the player's last 150 carries,
              rescaled to the projected yards per carry.
  QB rushing: same, but drawing from that QB's own rushes INCLUDING scrambles and
              kneels (league QB pool if <60 plays) — QB rushing has lots of 0/negative games.
  Passing:    normal, sd = 29% of projection (typical QB game-to-game spread).
  Receiving:  NegBin receptions (mean = projected receptions, var/mean 1.3) x bootstrap of
              the player's last 100 catches (position pool if <25), rescaled to projected
              yards per catch.
The edge is only as good as the projection: we're testing the projection vs Kalshi.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
import props_sim as ps  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = {"rush": "KXNFLRSHYDS", "pass": "KXNFLPASSYDS", "rec": "KXNFLRECYDS", "recs": "KXNFLREC", "comp": "KXNFLPASSCOMP", "td": "KXNFLTD"}
rng = np.random.default_rng(5)


def kalshi_markets(series):
    out, cur = [], ""
    for _ in range(20):
        url = f"{API}/markets?series_ticker={series}&status=open&limit=1000" + (f"&cursor={cur}" if cur else "")
        for a in range(6):
            try:
                d = json.load(urllib.request.urlopen(url, timeout=30)); break
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise
                time.sleep(2 * (a + 1))
        out += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
        time.sleep(1)
    return out


def nn(s):
    return re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s.lower()))


def match(name, projected):
    for k in projected:
        if nn(k) == nn(name):
            return k
    base = re.sub(r"\s+(Jr\.?|Sr\.?|II|III|IV)$", "", name)
    last, first = nn(base.split()[-1]), nn(base.split()[0])
    # same last name AND compatible first name (one is a prefix of the other, e.g. DJ/D.J.,
    # Mike/Michael would NOT match: Travis vs Trevor Etienne must never be merged)
    c = [k for k in projected if nn(k.split()[-1]) == last
         and (nn(k.split()[0]).startswith(first) or first.startswith(nn(k.split()[0])))]
    return c[0] if len(c) == 1 else None


def sim_rush(row, rushes, qb_plays):
    ab = f"{row.player.split()[0][0]}.{row.player.replace(' Jr.', '').split()[-1]}"
    if row.pos == "QB":
        pool = qb_plays[qb_plays.rusher_player_name == ab].rushing_yards.values
        if len(pool) < 60:
            pool = qb_plays.rushing_yards.values
        disp = 1.8
    else:
        pool = rushes[rushes.rusher_player_name == ab].sort_values("game_date").rushing_yards.values[-150:]
        if len(pool) < 30:
            pool = rushes[rushes.season >= 2025].rushing_yards.values
        disp = 2.5
    per = row.yds / max(row.rushes, 0.1)
    # rescale: shift-free multiplicative scaling of the pool to hit the projected yards/attempt
    scale = per / pool.mean() if pool.mean() > 0 else 1.0
    _, tot = ps.simulate(max(row.rushes, 0.3), pool, scale, disp, 100000)
    return tot


def sim_rec(row, catches):
    ab = f"{row.player.split()[0][0]}.{row.player.replace(' Jr.', '').split()[-1]}"
    pool = catches[catches.receiver_player_name == ab].sort_values("game_date").receiving_yards.values[-100:]
    if len(pool) < 25:
        pool = catches[catches.pos == row.pos].receiving_yards.values
    per = row.yds / max(row.rec, 0.05)
    scale = per / pool.mean() if pool.mean() > 0 else 1.0
    _, tot = ps.simulate(max(row.rec, 0.05), pool, scale, 1.3, 100000)
    return tot


def main(kind, path):
    proj = pd.read_csv(path)
    markets = kalshi_markets(SERIES[kind])
    if kind == "rush":
        rushes = ps.rushes()
        qb_plays = pd.read_parquet(ROOT / "data/qb_rush_plays.parquet")
        sims = {r.player: sim_rush(r, rushes, qb_plays) for r in proj.itertuples()}
    elif kind == "td":     # anytime TD: projection = expected TDs -> Poisson (matched Kalshi best, +0.5c bias)
        sims = {r.player: rng.poisson(r.td, 200000) for r in proj.itertuples()}
    elif kind == "comp":   # completions: NegBin, mean = projection, var/mean 1.13 (fitted 2024-25)
        sims = {}
        for r in proj.itertuples():
            p_ = 1 / 1.13
            sims[r.player] = rng.negative_binomial(r.comp * p_ / (1 - p_), p_, 200000)
    elif kind == "recs":   # receptions: NegBin count, mean = projected receptions, var/mean 1.2
        sims = {}
        for r in proj.itertuples():
            mu = max(r.rec, 0.05); p_ = 1 / 1.2
            sims[r.player] = rng.negative_binomial(mu * p_ / (1 - p_), p_, 200000)
    elif kind == "rec":
        catches = pd.read_parquet(ROOT / "data/catches.parquet")
        sims = {r.player: sim_rec(r, catches) for r in proj.itertuples()}
    else:
        sims = {r.player: rng.normal(r.yds, 0.29 * r.yds, 200000) for r in proj.itertuples()}
    # anchor on a book line when the projection file carries one (tools/book_props.py): rescale / refit so the
    # SIMULATED P(X > line) equals the books' no-vig P(over). Keeps the skewed shape (QB scrambles, backup WRs)
    # instead of assuming mean = median.
    if "line" in proj.columns and "p_over" in proj.columns:
        from scipy.stats import nbinom
        pl = proj.set_index("player")
        for k in list(sims):
            line, po = float(pl.loc[k, "line"]), float(pl.loc[k, "p_over"])
            if kind in ("rush", "rec", "pass"):
                x = np.asarray(sims[k], float); q = np.quantile(x, 1 - po)
                if q > 0:
                    sims[k] = x * (line / q)
            elif kind == "recs":
                lo, hi, p_ = 0.05, 20.0, 1 / 1.2
                for _ in range(50):
                    mu = (lo + hi) / 2
                    if nbinom.sf(np.floor(line), mu * p_ / (1 - p_), p_) < po:
                        lo = mu
                    else:
                        hi = mu
                sims[k] = rng.negative_binomial(mu * p_ / (1 - p_), p_, 200000)
    rows = []
    for m in markets:
        mm = re.match(r"(.+?):\s*(\d+)\+", m.get("yes_sub_title") or "")
        if not mm:
            continue
        k = match(mm.group(1).strip(), sims)
        if not k:
            continue
        thr = int(mm.group(2)); p = float((sims[k] >= thr).mean())
        for side, ask, pw in (("YES", m.get("yes_ask_dollars"), p), ("NO", m.get("no_ask_dollars"), 1 - p)):
            ask = float(ask) if ask else np.nan
            if not 0.03 <= ask <= 0.97:
                continue
            fee = probs.kalshi_fee(ask)
            edge = pw - (ask + fee)
            rows.append(dict(player=k, proj=float(proj.set_index("player").loc[k, {"recs": "rec", "comp": "comp"}.get(kind, "td" if kind == "td" else "yds")]), bet=f"{side} {thr}+",
                             ask_cents=round(ask * 100), model_prob=round(pw, 3),
                             edge=round(edge, 3), roi=round(edge / (ask + fee), 3),
                             open_interest=round(float(m.get("open_interest_fp") or 0))))
    d = pd.DataFrame(rows)
    out = ROOT / f"paper/kalshi_{kind}_edges.csv"
    d.to_csv(out, index=False)
    best = d.sort_values("edge", ascending=False).groupby("player").head(1).sort_values("edge", ascending=False)
    pd.set_option("display.width", 200)
    print(f"{len(markets)} Kalshi markets, {d.player.nunique()} players matched -> {out}")
    print(best.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
