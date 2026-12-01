"""Kalshi NBA win totals ("wins at least N") vs a market-implied season simulation (same method as
futures/win_totals.py for the NFL).

Fair model (built from the betting market, no opinion of ours):
  1. Power ratings fitted to every Pinnacle closing spread this season (data.py), recency-weighted
     (half-life HL days, tuned on next-day spread prediction): -home_spread = HFA + r_home - r_away.
  2. Games in Kalshi's open game markets use Kalshi's own mid price (games already tipped use the live
     price in the sim but never feed the ratings).
  3. Other games: P(home win) = Phi((HFA + r_home - r_away) / 12)   (sigma 11.8 by max-likelihood on 286 games).
  4. Teams short of 82 scheduled games (NBA Cup knockout slots still TBD) get filler neutral games vs an average team.
  5. Simulations with per-team season-long rating shocks. Edge = WORST of four scenarios:
     base (12/2.5), fat tails (13/3.5), thin tails (11.5/1.5), ratings re-set from current Kalshi game prices.
  python3 nba/src/win_totals.py        (run data.py schedule + spreads first)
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
sys.path.insert(0, str(ROOT.parent / "src"))
import probs  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
SIG, SHOCK, NSIM, HL = 12.0, 2.5, 40000, 21.0
NAME_FIX = {"Los Angeles Clippers": "LA Clippers"}
K2E = {"GSW": "GS", "NOP": "NO", "NYK": "NY", "SAS": "SA", "UTA": "UTAH", "WAS": "WSH"}


def get(u):
    for a in range(8):
        try:
            return json.load(urllib.request.urlopen(u, timeout=30))
        except Exception:
            time.sleep(2 * (a + 1))
    return {}


def load():
    s = pd.read_parquet(ROOT / "data/schedule.parquet")
    s = s[(s.home != "TBD") & (s.away != "TBD")].copy()
    sp = pd.read_parquet(ROOT / "data/spreads.parquet")
    sp["home_name"] = sp.home_name.replace(NAME_FIX)
    s["day"] = s.date.dt.tz_convert("America/New_York").dt.date
    sp["day"] = sp.commence.dt.tz_convert("America/New_York").dt.date
    s = s.merge(sp[["day", "home_name", "home_spread"]].drop_duplicates(["day", "home_name"]), on=["day", "home_name"], how="left")
    return s.reset_index(drop=True)


def ratings(s, anchors, hl=HL, asof=None):
    p = s[s.home_spread.notna()].copy()
    p["y"] = -p.home_spread
    if anchors:
        a = s[s.id.isin(anchors)].copy()
        a["y"] = [SIG * norm.ppf(anchors[i]) for i in a.id]
        p = pd.concat([p[~p.id.isin(anchors)], a])
    asof = asof or p.date.max()
    w = 0.5 ** ((asof - p.date).dt.total_seconds() / 86400 / hl)
    teams = sorted(set(s.home) | set(s.away)); ix = {t: i for i, t in enumerate(teams)}
    X = np.zeros((len(p), len(teams) + 1))
    for k, r in enumerate(p.itertuples()):
        X[k, ix[r.home]] += 1; X[k, ix[r.away]] -= 1; X[k, -1] = 0 if r.neutral else 1
    X = np.vstack([X, np.r_[np.ones(len(teams)), 0]])
    y = np.r_[p.y.values, 0]; ww = np.r_[w.values, 10]
    b = np.linalg.lstsq(X * np.sqrt(ww)[:, None], y * np.sqrt(ww), rcond=None)[0]
    return dict(zip(teams, b[:-1])), b[-1]


def tune_hl(s):
    out = {}
    days = sorted(s[s.home_spread.notna()].day.unique())
    for hl in (7, 14, 21, 35, 60):
        err = []
        for d in days[14::2]:
            past = s[s.day < d]
            r, hfa = ratings(past, {}, hl, asof=past.date.max())
            for x in s[(s.day == d) & s.home_spread.notna()].itertuples():
                err.append((0 if x.neutral else hfa) + r[x.home] - r[x.away] + x.home_spread)
        out[hl] = float(np.sqrt(np.mean(np.square(err))))
    return out


def kalshi_games(s):
    """{schedule id: P(home win)} from Kalshi's open NBA game markets (mid, spread <= 3c)."""
    ms, cur = [], ""
    for _ in range(5):
        d = get(f"{API}/markets?series_ticker=KXNBAGAME&status=open&limit=1000" + (f"&cursor={cur}" if cur else ""))
        ms += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    ev = {}
    for m in ms:
        b, a = m.get("yes_bid_dollars"), m.get("yes_ask_dollars")
        if not b or not a or float(a) - float(b) > 0.03:
            continue
        code = m["ticker"].split("-")[-1]
        ev.setdefault(m["event_ticker"], {})[K2E.get(code, code)] = ((float(a) + float(b)) / 2, m.get("occurrence_datetime") or m["close_time"])
    rem = s[s.hs.isna()]
    out = {}
    for e, tm in ev.items():
        if len(tm) != 2:
            continue
        x, y = tm
        when = pd.Timestamp(tm[x][1])
        g = rem[((rem.home == x) & (rem.away == y)) | ((rem.home == y) & (rem.away == x))]
        g = g[(g.date - when).abs() < pd.Timedelta(days=2)]
        if len(g):
            g = g.iloc[0]
            out[g.id] = tm[g.home][0] / (tm[x][0] + tm[y][0])
    return out


def main():
    s = load()
    anchors = kalshi_games(s)
    started = set(s.id[s.date <= pd.Timestamp.now(tz="UTC")])
    r, hfa = ratings(s, {k: v for k, v in anchors.items() if k not in started})
    rem = s[s.hs.isna()].copy()
    done = s[s.hs.notna()]
    teams = sorted(r); ix = {t: i for i, t in enumerate(teams)}
    wins = {t: 0 for t in teams}; played = {t: 0 for t in teams}
    for x in done.itertuples():
        wins[x.home if x.hs > x.as_ else x.away] += 1; played[x.home] += 1; played[x.away] += 1
    sched = {t: played[t] + ((rem.home == t) | (rem.away == t)).sum() for t in teams}
    filler = {t: 82 - n for t, n in sched.items() if n < 82}
    # current ratings re-set from this round of Kalshi game prices (fresh injury / rest news)
    rcur = dict(r)
    for x in rem[rem.id.isin(anchors) & ~rem.id.isin(started)].itertuples():
        sp = SIG * norm.ppf(anchors[x.id]) - (0 if x.neutral else hfa)
        rcur[x.home] = sp + r[x.away]; rcur[x.away] = r[x.home] - sp

    def sim(sig, shk, seed, rr):
        rng = np.random.default_rng(seed)
        shock = rng.normal(0, shk, (NSIM, len(teams)))
        W = np.tile(np.array([wins[t] for t in teams], float), (NSIM, 1))
        for x in rem.itertuples():
            h, a = ix[x.home], ix[x.away]
            if x.id in anchors:
                p = np.full(NSIM, anchors[x.id])
            else:
                p = norm.cdf(((0 if x.neutral else hfa) + rr[x.home] - rr[x.away] + shock[:, h] - shock[:, a]) / sig)
            hw = rng.random(NSIM) < p
            W[:, h] += hw; W[:, a] += ~hw
        for t, n in filler.items():
            i = ix[t]
            W[:, i] += (rng.random((NSIM, n)) < norm.cdf((rr[t] + shock[:, [i]]) / sig)).sum(1)
        return W

    Ws = [sim(SIG, SHOCK, 0, r), sim(13.0, 3.5, 1, r), sim(11.5, 1.5, 2, r), sim(SIG, SHOCK, 3, rcur)]
    ms, cur = [], ""
    for _ in range(5):
        d = get(f"{API}/markets?series_ticker=KXNBAWINS&status=open&limit=1000" + (f"&cursor={cur}" if cur else ""))
        ms += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    rows = []
    for m in ms:
        code, n = m["ticker"].split("-")[1][2:], int(m["ticker"].split("-")[2])
        t = K2E.get(code, code)
        if t not in ix:
            print("unmapped", m["ticker"]); continue
        ps = [float((w[:, ix[t]] >= n).mean()) for w in Ws]
        pf, lo, hi = ps[0], min(ps), max(ps)
        a, b = m.get("yes_ask_dollars"), m.get("yes_bid_dollars")
        a = float(a) if a else np.nan; b = float(b) if b else np.nan
        ey = lo - (a + float(probs.kalshi_fee(a))) if 0 < a < 1 else np.nan
        en = (1 - hi) - ((1 - b) + float(probs.kalshi_fee(1 - b))) if 0 < b < 1 else np.nan
        rows.append(dict(team=t, record=f"{wins[t]}-{played[t] - wins[t]}", line=f"{n}+", fair=round(pf, 3),
                         fair_range=f"{lo:.2f}-{hi:.2f}", proj_wins=round(float(Ws[0][:, ix[t]].mean()), 1), bid=b, ask=a,
                         spread=a - b, edge_yes=ey, edge_no=en, vol=float(m.get("volume_fp") or 0)))
    d = pd.DataFrame(rows)
    d["best"] = np.where(d.edge_yes.fillna(-9) >= d.edge_no.fillna(-9), "YES", "NO")
    d["edge"] = d[["edge_yes", "edge_no"]].max(axis=1)
    d = d.sort_values("edge", ascending=False)
    d.to_csv(ROOT / "win_totals_board.csv", index=False)
    print(f"HFA {hfa:.2f}; {len(rem)} games left; {len(anchors)} priced from Kalshi game markets; filler games {filler}")
    print("ratings:", {k: round(v, 1) for k, v in sorted(r.items(), key=lambda kv: -kv[1])})
    pd.set_option("display.width", 220)
    cols = ["team", "record", "proj_wins", "line", "fair", "fair_range", "bid", "ask", "best", "edge", "vol"]
    print(d[(d.spread <= 0.05) & (d.vol >= 5000)][cols].head(30).round(3).to_string(index=False))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "tune":
        print(tune_hl(load()))
    else:
        main()
