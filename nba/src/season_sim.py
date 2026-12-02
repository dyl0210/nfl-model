"""NBA 2026-27 season simulator -> fair prices for Kalshi season futures (win totals, playoffs, seeds, divisions,
best/worst record), the same approach that found edges in NFL win totals.

Ratings: weighted least squares on this season's closing spreads (market's view of each game, recency-weighted,
half-life HL days): -home_spread = HFA + r_home - r_away. Remaining games simulated with margin ~ N(diff, SIG) and a
per-simulation team strength shock N(0, SHOCK) (injuries / regression over the rest of the season).
SIG is taken from this season's residual (actual margin - closing spread).
  python3 nba/src/season_sim.py          -> nba/reports/season_sim.md + nba/paper/season_board_<date>.csv
"""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(ROOT.parent / "eda/src"))
from fetch import API, get  # noqa: E402
import probs  # noqa: E402

HL, SHOCK, NSIM = 30.0, 2.0, 20000
CONF = {"E": "ATL BOS BKN CHA CHI CLE DET IND MIA MIL NY ORL PHI TOR WSH".split(),
        "W": "DAL DEN GS HOU LAC LAL MEM MIN NO OKC PHX POR SAC SA UTAH".split()}
DIV = {"Atlantic": "BOS BKN NY PHI TOR", "Central": "CHI CLE DET IND MIL", "Southeast": "ATL CHA MIA ORL WSH",
       "Northwest": "DEN MIN OKC POR UTAH", "Pacific": "GS LAC LAL PHX SAC", "Southwest": "DAL HOU MEM NO SA"}
K2E = {"GSW": "GS", "NOP": "NO", "NYK": "NY", "SAS": "SA", "UTA": "UTAH", "WAS": "WSH", "BRK": "BKN", "PHO": "PHX"}


def ratings():
    s = pd.read_parquet(ROOT / "data/schedule.parquet"); p = pd.read_parquet(ROOT / "data/spreads.parquet")
    p["d"] = pd.to_datetime(p.commence).dt.date; s["d"] = s.date.dt.date
    m = s.merge(p, on=["d", "home_name", "away_name"]).dropna(subset=["home_spread"])
    teams = sorted(set(s.home) | set(s.away)); ix = {t: i for i, t in enumerate(teams)}
    X = np.zeros((len(m), len(teams) + 1)); X[:, -1] = 1
    for k, r in enumerate(m.itertuples()):
        X[k, ix[r.home]] += 1; X[k, ix[r.away]] -= 1
    y = -m.home_spread.values
    age = (pd.Timestamp.now(tz="UTC") - m.date).dt.total_seconds().values / 86400
    w = 0.5 ** (age / HL)
    A = np.vstack([X * np.sqrt(w)[:, None], np.r_[np.ones(len(teams)), 0][None, :] * 10])   # sum of ratings = 0
    b = np.r_[y * np.sqrt(w), 0]
    beta = np.linalg.lstsq(A, b, rcond=None)[0]
    r = pd.Series(beta[:-1], index=teams); hfa = beta[-1]
    played = m.dropna(subset=["hs"]); sig = float(np.std((played.hs - played.as_) - (-played.home_spread)))
    return r.sort_values(ascending=False), hfa, sig, s


def simulate():
    r, hfa, sig, s = ratings()
    teams = list(r.index); ix = {t: i for i, t in enumerate(teams)}
    done = s.dropna(subset=["hs"]); rem = s[s.hs.isna()]
    w0 = np.zeros(len(teams))
    for g in done.itertuples():
        w0[ix[g.home if g.hs > g.as_ else g.away]] += 1
    rng = np.random.default_rng(7)
    shock = rng.normal(0, SHOCK, (NSIM, len(teams)))
    hi = rem.home.map(ix).values; ai = rem.away.map(ix).values
    mu = (r.values[hi] - r.values[ai] + hfa)[None, :] + shock[:, hi] - shock[:, ai]
    home_win = (mu + rng.normal(0, sig, mu.shape)) > 0
    W = np.tile(w0, (NSIM, 1))
    for j in range(len(rem)):
        np.add.at(W, (np.arange(NSIM), np.where(home_win[:, j], hi[j], ai[j])), 1)
    W = W + rng.random(W.shape) * 0.01        # random tiebreak
    return pd.DataFrame(W, columns=teams), r, hfa, sig, w0


def derived(W):
    out = {}
    for c, tm in CONF.items():
        rank = W[tm].rank(axis=1, ascending=False)
        out[f"seed1_{c}"] = (rank == 1).mean()
        out[f"top6_{c}"] = (rank <= 6).mean()
        out[f"top10_{c}"] = (rank <= 10).mean()
        # play-in: 7v8 winner = 7 seed; 9v10 winner plays 7v8 loser -> approx each of 7-10 by seed odds
        p_playin_make = {7: 0.75, 8: 0.55, 9: 0.40, 10: 0.30}
        mk = (rank <= 6).astype(float)
        for k, v in p_playin_make.items():
            mk += (rank == k) * v
        out[f"playoff_{c}"] = mk.mean()
    for d, tm in DIV.items():
        tm = tm.split(); out[f"div_{d}"] = (W[tm].rank(axis=1, ascending=False) == 1).mean()
    rk = W.rank(axis=1, ascending=False)
    out["best"] = (rk == 1).mean(); out["worst"] = (W.rank(axis=1) == 1).mean()
    return out


def kalshi(series):
    rows = []
    d = get(f"{API}/events?series_ticker={series}&status=open&with_nested_markets=true&limit=200")
    for e in d.get("events", []):
        for m in e.get("markets", []):
            rows.append(dict(event=e["event_ticker"], ticker=m["ticker"], sub=m.get("yes_sub_title"), floor=m.get("floor_strike"),
                             bid=float(m.get("yes_bid_dollars") or 0), ask=float(m.get("yes_ask_dollars") or 0),
                             vol=float(m.get("volume_fp") or 0), title=m.get("title")))
    return pd.DataFrame(rows)


def team_of(code):
    return K2E.get(code, code)


def main():
    W, r, hfa, sig, w0 = simulate()
    der = derived(W)
    rows = []
    kw = kalshi("KXNBAWINS")
    for row in kw.itertuples():
        t = team_of(row.event.split("-")[1][2:])
        if t not in W or row.floor is None:
            continue
        p = float((W[t] >= row.floor).mean())
        rows.append(dict(market="wins", team=t, line=f"{int(row.floor)}+", fair=p, bid=row.bid, ask=row.ask, vol=row.vol, ticker=row.ticker))
    for series, key in (("KXNBAPLAYOFF", "playoff"), ("KXNBAEAST1SEED", "seed1_E"), ("KXNBAWEST1SEED", "seed1_W"),
                        ("KXNBAATLANTIC", "div_Atlantic"), ("KXNBACENTRAL", "div_Central"), ("KXNBASOUTHEAST", "div_Southeast"),
                        ("KXNBANORTHWEST", "div_Northwest"), ("KXNBAPACIFIC", "div_Pacific"), ("KXNBASOUTHWEST", "div_Southwest"),
                        ("KXNBARECORD", "record")):
        kd = kalshi(series)
        for row in kd.itertuples():
            t = team_of(row.ticker.split("-")[-1])
            if t not in W:
                continue
            if key == "playoff":
                c = "E" if t in CONF["E"] else "W"; p = der[f"playoff_{c}"][t]
            elif key == "record":
                p = der["best"][t] if "BEST" in row.event.upper() or "best" in (row.title or "").lower() else der["worst"][t]
            else:
                p = der[key].get(t, np.nan)
            rows.append(dict(market=series, team=t, line=row.sub, fair=float(p), bid=row.bid, ask=row.ask, vol=row.vol, ticker=row.ticker))
    b = pd.DataFrame(rows)
    fee = lambda x: float(probs.kalshi_fee(x))
    b["edge_yes"] = b.fair - b.ask - b.ask.map(fee)
    b["edge_no"] = (1 - b.fair) - (1 - b.bid) - (1 - b.bid).map(fee)
    b["best"] = b[["edge_yes", "edge_no"]].max(axis=1)
    b = b[(b.ask > 0) & (b.ask < 1)].sort_values("best", ascending=False)
    out = ROOT / "paper"; out.mkdir(exist_ok=True)
    b.to_csv(out / f"season_board_{date.today():%Y%m%d}.csv", index=False)
    proj = pd.DataFrame(dict(rating=r.round(1), wins_now=pd.Series(w0, index=r.index), mean_wins=W.mean().round(1),
                             p10=W.quantile(.1).round(0), p90=W.quantile(.9).round(0))).sort_values("mean_wins", ascending=False)
    md = [f"# NBA season sim ({date.today()}): HFA {hfa:.2f}, game SD {sig:.1f}, team shock SD {SHOCK}, half-life {HL}d", "",
          proj.to_markdown(), "", "## Best edges (after taker fee; liquid only: spread <= 6c)", "",
          b[(b.ask - b.bid <= 0.06)].head(30).round(3).to_markdown(index=False)]
    (ROOT / "reports/season_sim.md").write_text("\n".join(md)); print("\n".join(md))


if __name__ == "__main__":
    main()
