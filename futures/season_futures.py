"""Kalshi NFL season futures (division winners, playoffs, #1 seed, seeds, head-to-head wins, division
win totals, "any team N+ wins") vs the same market-implied season sim as win_totals.py.

Sim keeps every game result, so standings use (approximate) NFL tiebreakers:
  division: wins, then head-to-head vs teams tied on wins, then division wins, then conference wins, then coin flip
  seeding / wild cards: wins, then conference wins, then coin flip
Ties (draws) in finished games count as half a win; remaining games can't tie.
Scenarios (edge = WORST of them): base (13.5/2.0), fat tails (14.5/3.0), thin tails (13.0/1.0), ratings re-set from
this week's Kalshi game prices, and pure coin-flip tiebreaks (bounds the tiebreaker approximation).
  python3 futures/season_futures.py <nflverse games.csv>
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from win_totals import SIG, SHOCK, apply_qb_overrides, kalshi_games, ratings  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
NSIM = 20000
DIVS = {"AFCEAST": ["BUF", "MIA", "NE", "NYJ"], "AFCNORTH": ["BAL", "CIN", "CLE", "PIT"],
        "AFCSOUTH": ["HOU", "IND", "JAX", "TEN"], "AFCWEST": ["DEN", "KC", "LV", "LAC"],
        "NFCEAST": ["DAL", "NYG", "PHI", "WAS"], "NFCNORTH": ["CHI", "DET", "GB", "MIN"],
        "NFCSOUTH": ["ATL", "CAR", "NO", "TB"], "NFCWEST": ["ARI", "LA", "SF", "SEA"]}
CODE = {"JAC": "JAX", "LAR": "LA"}


def get(u):
    for a in range(8):
        try:
            return json.load(urllib.request.urlopen(u, timeout=30))
        except Exception:
            time.sleep(2 * (a + 1))
    return {}


def markets(series):
    out, cur = [], ""
    for _ in range(5):
        d = get(f"{API}/markets?series_ticker={series}&status=open&limit=1000" + (f"&cursor={cur}" if cur else ""))
        out += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    time.sleep(0.4)
    return out


def setup(games_csv):
    g = pd.read_csv(games_csv, low_memory=False)
    s = g[(g.season == 2026) & (g.game_type == "REG")].copy().reset_index(drop=True)
    anchors = kalshi_games(s)
    kick = pd.to_datetime(s.gameday + " " + s.gametime.fillna("13:00")).dt.tz_localize("America/New_York")
    started = set(s.game_id[kick <= pd.Timestamp.now(tz="UTC")])
    r, hfa, _ = ratings(s, {k: v for k, v in anchors.items() if k not in started})
    r = apply_qb_overrides(r)
    rcur = dict(r)
    for x in s[s.result.isna() & s.game_id.isin(anchors) & ~s.game_id.isin(started)].itertuples():
        sp = SIG * norm.ppf(anchors[x.game_id]) - (0 if x.location == "Neutral" else hfa)
        rcur[x.home_team] = sp + r[x.away_team]; rcur[x.away_team] = r[x.home_team] - sp
    return s, anchors, r, rcur, hfa


def simulate(s, anchors, r, hfa, sig, shk, seed):
    """Returns per-sim home-win score (1, 0, 0.5) for every game: array (NSIM, n_games)."""
    rng = np.random.default_rng(seed)
    teams = sorted(r); ix = {t: i for i, t in enumerate(teams)}
    shock = rng.normal(0, shk, (NSIM, len(teams)))
    H = np.zeros((NSIM, len(s)))
    for k, x in enumerate(s.itertuples()):
        if pd.notna(x.result):
            H[:, k] = 1.0 if x.result > 0 else (0.0 if x.result < 0 else 0.5)
            continue
        if x.game_id in anchors:
            p = np.full(NSIM, anchors[x.game_id])
        else:
            mu = (0 if x.location == "Neutral" else hfa) + r[x.home_team] - r[x.away_team] \
                + shock[:, ix[x.home_team]] - shock[:, ix[x.away_team]]
            p = norm.cdf(mu / sig)
        H[:, k] = rng.random(NSIM) < p
    return H


def standings(s, H, coin_only, seed):
    rng = np.random.default_rng(seed + 100)
    teams = sorted(set(s.home_team)); ix = {t: i for i, t in enumerate(teams)}
    div_of = {t: d for d, ts in DIVS.items() for t in ts}
    n = len(teams)
    W = np.zeros((NSIM, n)); DW = np.zeros((NSIM, n)); CW = np.zeros((NSIM, n))
    H2H = np.zeros((NSIM, n, n))
    for k, x in enumerate(s.itertuples()):
        h, a = ix[x.home_team], ix[x.away_team]
        hw = H[:, k]
        W[:, h] += hw; W[:, a] += 1 - hw
        H2H[:, h, a] += hw; H2H[:, a, h] += 1 - hw
        if div_of[x.home_team] == div_of[x.away_team]:
            DW[:, h] += hw; DW[:, a] += 1 - hw
        if div_of[x.home_team][:3] == div_of[x.away_team][:3]:
            CW[:, h] += hw; CW[:, a] += 1 - hw
    noise = rng.random((NSIM, n)) * 1e-4
    res = dict(W=W, teams=teams, divwin=np.zeros((NSIM, n), bool), seed=np.zeros((NSIM, n), int))
    for d, ts in DIVS.items():
        ii = [ix[t] for t in ts]
        if coin_only:
            key = W[:, ii] + noise[:, ii]
        else:
            tied_h2h = np.stack([sum((W[:, i] == W[:, j]) * H2H[:, i, j] for j in ii if j != i) for i in ii], 1)
            key = W[:, ii] + 0.1 * tied_h2h + 0.01 * DW[:, ii] + 0.0005 * CW[:, ii] + noise[:, ii]
        win = np.array(ii)[key.argmax(1)]
        res["divwin"][np.arange(NSIM), win] = True
    for conf in ("AFC", "NFC"):
        ii = np.array([ix[t] for d, ts in DIVS.items() if d.startswith(conf) for t in ts])
        key = W[:, ii] + (0 if coin_only else 0.01 * CW[:, ii]) + noise[:, ii]
        dw = res["divwin"][:, ii]
        k1 = np.where(dw, key + 100, key)              # division winners take seeds 1-4, then wild cards 5-7
        order = np.argsort(-k1, 1)
        for rank in range(7):
            res["seed"][np.arange(NSIM), ii[order[:, rank]]] = rank + 1
    res["ix"] = ix
    return res


def price(m, p):
    a, b = m.get("yes_ask_dollars"), m.get("yes_bid_dollars")
    a = float(a) if a else np.nan; b = float(b) if b else np.nan
    return a, b


def main(games_csv):
    s, anchors, r, rcur, hfa = setup(games_csv)
    scen = [(r, SIG, SHOCK, False), (r, 14.0, 4.0, False), (r, 13.0, 2.0, False), (rcur, SIG, SHOCK, False), (r, SIG, SHOCK, True)]
    R = []
    for k, (rr, sig, shk, coin) in enumerate(scen):
        H = simulate(s, anchors, rr, hfa, sig, shk, k)
        R.append(standings(s, H, coin, k))
        print("scenario", k, "done", flush=True)
    ix = R[0]["ix"]
    t_ = lambda c: CODE.get(c, c)
    jobs = []   # (series, label, function(res) -> prob array over sims, market)
    for d in DIVS:
        for m in markets(f"KXNFL{d}"):
            t = t_(m["ticker"].split("-")[-1])
            if t in ix:
                jobs.append(("division", f"{t} wins {d}", lambda z, i=ix[t]: z["divwin"][:, i], m))
    for m in markets("KXNFLPLAYOFF"):
        t = t_(m["ticker"].split("-")[-1])
        if t in ix:
            jobs.append(("playoffs", f"{t} makes playoffs", lambda z, i=ix[t]: z["seed"][:, i] > 0, m))
    for m in markets("KXNFL1SEED"):
        t = t_(m["ticker"].split("-")[-1])
        if t in ix:
            jobs.append(("1 seed", f"{t} #1 seed", lambda z, i=ix[t]: z["seed"][:, i] == 1, m))
    for m in markets("KXNFLSEED"):
        n, t = int(m["ticker"].split("-")[1][-1]), t_(m["ticker"].split("-")[-1])
        if t in ix:
            jobs.append(("exact seed", f"{t} #{n} seed", lambda z, i=ix[t], n=n: z["seed"][:, i] == n, m))
    for m in markets("KXNFLSEEDOU"):
        code = m["ticker"].split("-")[-1]; t, n = t_(code[:-1]), int(code[-1])
        if t in ix:
            jobs.append(("seed or better", f"{t} #{n} seed or better", lambda z, i=ix[t], n=n: (z["seed"][:, i] > 0) & (z["seed"][:, i] <= n), m))
    for m in markets("KXNFLH2HWINS"):
        pair, raw = m["ticker"].split("-")[1][2:], m["ticker"].split("-")[-1]
        me, o = t_(raw), t_(pair.replace(raw, "", 1))
        if me in ix and o in ix:
            jobs.append(("h2h wins", f"{me} more wins than {o}", lambda z, i=ix[me], j=ix[o]: (z["W"][:, i] > z["W"][:, j]) + 0.5 * (z["W"][:, i] == z["W"][:, j]), m))   # equal wins settle 50/50 (Kalshi rules)
    for m in markets("KXNFLDIVISIONWINS"):
        d, n = m["ticker"].split("-")[1][2:], int(m["ticker"].split("-")[2])
        if d in DIVS:
            jobs.append(("division total", f"{d} {n}+ total wins", lambda z, ii=[ix[t] for t in DIVS[d]], n=n: z["W"][:, ii].sum(1) >= n, m))
    for m in markets("KXNFLWINS-ANY"):
        n = int(m["ticker"].split("-")[-1])
        jobs.append(("any team", f"any team {n}+ wins", lambda z, n=n: z["W"].max(1) >= n, m))
    rows = []
    for kind, label, f, m in jobs:
        ps = [float(np.mean(f(z))) for z in R]
        p, lo, hi = ps[0], min(ps), max(ps)
        a, b = price(m, p)
        ey = lo - (a + float(probs.kalshi_fee(a))) if 0 < a < 1 else np.nan
        en = (1 - hi) - ((1 - b) + float(probs.kalshi_fee(1 - b))) if 0 < b < 1 else np.nan
        rows.append(dict(kind=kind, market=label, ticker=m["ticker"], fair=round(p, 3), fair_range=f"{lo:.2f}-{hi:.2f}",
                         bid=b, ask=a, spread=round(a - b, 2) if a == a and b == b else np.nan,
                         edge_yes=ey, edge_no=en, vol=float(m.get("volume_fp") or 0)))
    d = pd.DataFrame(rows)
    d["best"] = np.where(d.edge_yes.fillna(-9) >= d.edge_no.fillna(-9), "YES", "NO")
    d["edge"] = d[["edge_yes", "edge_no"]].max(axis=1)
    d = d.sort_values("edge", ascending=False)
    d.to_csv(ROOT / "futures/season_futures_board.csv", index=False)
    pd.set_option("display.width", 220); pd.set_option("display.max_colwidth", 40)
    cols = ["kind", "market", "fair", "fair_range", "bid", "ask", "best", "edge", "vol"]
    print(d[(d.spread <= 0.05) & (d.edge >= 0.03)][cols].round(3).head(40).to_string(index=False))
    print("\nwide-spread (>5c) markets with edge >= 5%:")
    print(d[(d.spread > 0.05) & (d.edge >= 0.05)][cols].round(3).head(15).to_string(index=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
