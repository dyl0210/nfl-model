"""Kalshi NFL season win totals ("wins at least N") vs a market-implied simulation.

Fair model (no opinion of ours, built from the betting market):
  1. Power ratings fitted to every 2026 closing spread (nflverse spread_line, home-perspective),
     recency-weighted (half-life 4 weeks): spread = HFA + r_home - r_away (weighted least squares).
  2. Games already posted for this week use the de-vigged closing/current moneyline directly.
  3. Other remaining games: P(home win) = Phi((HFA + r_home - r_away) / 13.5).
  4. 50,000 season sims (in-progress games use Kalshi's live price; only unstarted games feed the ratings); each team's rating gets a sim-level shock N(0, 1.5) so injuries/form drift
     fatten the tails the way they do in reality. Ties ignored (~0.3% of games; a tie is not a win).
Kalshi edge = P(fair) - (ask + taker fee) for YES, (1 - P) - ((1 - bid) + fee) for NO.
  python3 futures/win_totals.py <nflverse games.csv> live
Edges use the WORST of four sims (base 13.5/2.0, fat tails 14.5/3.0, thin tails 13.0/1.0, ratings re-set from this week's Kalshi game prices).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import probs  # noqa: E402

KALSHI = {"LAR": "LA", "LA": "LA", "LAC": "LAC", "LV": "LV", "JAC": "JAX", "WAS": "WAS", "NYJ": "NYJ", "NYG": "NYG"}
SIG, SHOCK, NSIM, HL = 13.0, 3.0, 50000, 1.5   # SIG/SHOCK calibrated on 2015-25 seasons frozen at week 12 (futures/calibration_wins.md)   # HL: best next-week spread RMSE (2.77 pts) on weeks 6-13


def ratings(s, anchors=None):
    """anchors: {game_id: P(home win)} from Kalshi's own open game markets; added as spread observations."""
    p = s[s.spread_line.notna()].copy()
    if anchors:
        a = s[s.game_id.isin(anchors)].copy()
        a["spread_line"] = [SIG * norm.ppf(anchors[i]) for i in a.game_id]
        p = pd.concat([p[~p.game_id.isin(anchors)], a])
    last = s[s.result.notna()].week.max() + 1
    w = 0.5 ** ((last - p.week) / HL)
    teams = sorted(set(s.home_team) | set(s.away_team))
    ix = {t: i for i, t in enumerate(teams)}
    X = np.zeros((len(p), len(teams) + 1))
    for k, r in enumerate(p.itertuples()):
        X[k, ix[r.home_team]] += 1; X[k, ix[r.away_team]] -= 1
        X[k, -1] = 0 if r.location == "Neutral" else 1
    X = np.vstack([X, np.r_[np.ones(len(teams)), 0]])          # ratings sum to 0
    y = np.r_[p.spread_line.values, 0]; ww = np.r_[w.values, 10]
    b = np.linalg.lstsq(X * np.sqrt(ww)[:, None], y * np.sqrt(ww), rcond=None)[0]
    resid = (X @ b - y)[:-1]
    return dict(zip(teams, b[:-1])), b[-1], float(np.sqrt(np.average(resid ** 2, weights=w)))


def kalshi_games(s):
    """Mid of Kalshi's open NFL game markets -> {game_id: P(home win)} for remaining games."""
    import urllib.request, time
    API = "https://api.elections.kalshi.com/trade-api/v2"
    for a in range(6):
        try:
            d = json.load(urllib.request.urlopen(f"{API}/markets?series_ticker=KXNFLGAME&status=open&limit=500", timeout=30)); break
        except Exception:
            time.sleep(3 * (a + 1))
    mp = {"JAC": "JAX", "LAR": "LA"}
    rem = s[s.result.isna()]
    ev = {}
    for m in d.get("markets", []):
        b, k = m.get("yes_bid_dollars"), m.get("yes_ask_dollars")
        if not b or not k or float(k) - float(b) > 0.03:
            continue
        ev.setdefault(m["event_ticker"], {})[mp.get(m["ticker"].split("-")[-1], m["ticker"].split("-")[-1])] = (float(b) + float(k)) / 2
    out = {}
    for e, tm in ev.items():
        if len(tm) != 2:
            continue
        x, y = tm
        g = rem[((rem.home_team == x) & (rem.away_team == y)) | ((rem.home_team == y) & (rem.away_team == x))]
        if len(g):
            g = g.sort_values("week").iloc[0]
            out[g.game_id] = tm[g.home_team] / (tm[x] + tm[y])
    return out


def kalshi_ladder():
    import urllib.request, time
    API = "https://api.elections.kalshi.com/trade-api/v2"
    out, cur = [], ""
    for _ in range(5):
        for a in range(6):
            try:
                d = json.load(urllib.request.urlopen(f"{API}/markets?series_ticker=KXNFLWINS&status=open&limit=1000"
                                                     + (f"&cursor={cur}" if cur else ""), timeout=30)); break
            except Exception:
                time.sleep(3 * (a + 1))
        out += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    return out


def apply_qb_overrides(r):
    """futures/qb_overrides.json: {team: {"delta": points}} for QB changes the spread history doesn't know yet
    (written by alerts/qb_reprice.py on QB-out news, or by hand). Applied to every non-anchored remaining game."""
    f = Path(__file__).parent / "qb_overrides.json"
    if f.exists():
        for team, o in json.load(open(f)).items():
            if team in r:
                r[team] += float(o.get("delta", 0))
    return r


def devig(ml_h, ml_a):
    imp = lambda o: 100 / (o + 100) if o > 0 else -o / (-o + 100)
    a, b = imp(ml_h), imp(ml_a)
    return a / (a + b)


def main(games_csv, kjson):
    g = pd.read_csv(games_csv, low_memory=False)
    s = g[(g.season == 2026) & (g.game_type == "REG")].copy()
    anchors = kalshi_games(s)
    kick = pd.to_datetime(s.gameday + " " + s.gametime.fillna("13:00")).dt.tz_localize("America/New_York")
    started = set(s.game_id[kick <= pd.Timestamp.now(tz="UTC")])
    r, hfa, rmse = ratings(s, {k: v for k, v in anchors.items() if k not in started})
    r = apply_qb_overrides(r)
    done, rem = s[s.result.notna()], s[s.result.isna()].copy()
    wins = {t: 0.0 for t in r}
    for x in done.itertuples():
        if x.result > 0: wins[x.home_team] += 1
        elif x.result < 0: wins[x.away_team] += 1
    def ph(x):
        if x.game_id in anchors:
            return anchors[x.game_id], "kalshi"
        if pd.notna(x.home_moneyline) and pd.notna(x.away_moneyline):
            return devig(x.home_moneyline, x.away_moneyline), "line"
        return None, "rating"
    rem["p_line"], rem["src"] = zip(*[ph(x) for x in rem.itertuples()])
    teams = sorted(r); ix = {t: i for i, t in enumerate(teams)}

    # "current" ratings: each team re-rated from THIS week's Kalshi game price (the freshest market view:
    # injuries, QB changes), holding the opponent at its fitted rating.
    rcur = dict(r)
    nxt = rem[rem.game_id.isin(anchors) & ~rem.game_id.isin(started)]
    for x in nxt.itertuples():
        sp = SIG * norm.ppf(anchors[x.game_id]) - (0 if x.location == "Neutral" else hfa)
        rcur[x.home_team] = sp + r[x.away_team]
        rcur[x.away_team] = r[x.home_team] - sp
    print("biggest re-rates from this week's Kalshi game prices:",
          {k: round(rcur[k] - r[k], 1) for k in sorted(r, key=lambda k: -abs(rcur[k] - r[k]))[:8]})

    def sim(sig, shk, seed=0, rr=None):
        rr = rr or r
        rng = np.random.default_rng(seed)
        shock = rng.normal(0, shk, (NSIM, len(teams)))
        W = np.tile([wins[t] for t in teams], (NSIM, 1))
        for x in rem.itertuples():
            h, a = ix[x.home_team], ix[x.away_team]
            if x.p_line is not None and not np.isnan(x.p_line):
                p = np.full(NSIM, x.p_line)
            else:
                mu = (0 if x.location == "Neutral" else hfa) + rr[x.home_team] - rr[x.away_team] + shock[:, h] - shock[:, a]
                p = norm.cdf(mu / sig)
            hw = rng.random(NSIM) < p
            W[:, h] += hw; W[:, a] += ~hw
        return W
    Ws = [sim(SIG, SHOCK), sim(14.0, 4.0, 1), sim(13.0, 2.0, 2), sim(SIG, SHOCK, 3, rcur)]   # base, fat, thin, current-week re-rate
    W = Ws[0]
    ms = kalshi_ladder() if kjson == "live" else json.load(open(kjson))
    rows = []
    for m in ms:
        tk = m["ticker"]                       # KXNFLWINS-27IND-8
        code, n = tk.split("-")[1][2:], int(tk.split("-")[2])
        t = KALSHI.get(code, code)
        if t not in ix:
            print("unmapped", tk); continue
        pfs = [float((w[:, ix[t]] >= n).mean()) for w in Ws]
        pf, plo, phi = pfs[0], min(pfs), max(pfs)
        a, b = m.get("yes_ask_dollars"), m.get("yes_bid_dollars")
        a = float(a) if a else np.nan; b = float(b) if b else np.nan
        ey = plo - (a + float(probs.kalshi_fee(a))) if 0 < a < 1 else np.nan            # worst case across sims
        en = (1 - phi) - ((1 - b) + float(probs.kalshi_fee(1 - b))) if 0 < b < 1 else np.nan
        rows.append(dict(team=t, wins_now=wins[t], line=f"{n}+", fair=round(pf, 3), fair_range=f"{plo:.2f}-{phi:.2f}", bid=b, ask=a,
                         edge_yes=ey, edge_no=en, vol=float(m.get("volume_fp") or 0),
                         rem_games=int(((rem.home_team == t) | (rem.away_team == t)).sum())))
    d = pd.DataFrame(rows)
    d["best"] = np.where(d.edge_yes.fillna(-9) >= d.edge_no.fillna(-9), "YES", "NO")
    d["edge"] = d[["edge_yes", "edge_no"]].max(axis=1)
    out = ROOT / "futures/win_totals_board.csv"
    d.sort_values("edge", ascending=False).to_csv(out, index=False)
    print(f"HFA {hfa:.2f}, rating fit RMSE vs spreads {rmse:.2f} pts; {len(rem)} games left; "
          f"{(rem.src == 'kalshi').sum()} priced from Kalshi game markets, {(rem.src == 'line').sum()} from posted moneylines")
    print("ratings:", {k: round(v, 1) for k, v in sorted(r.items(), key=lambda kv: -kv[1])})
    pd.set_option("display.width", 200)
    print(d.sort_values("edge", ascending=False).head(30).round(3).to_string(index=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
