"""NHL 2026-27 season simulator with the bottom-up game model -> fair prices for Kalshi season futures
(playoff qualifier, division winners, Presidents' Trophy).

Every remaining regular-season game (NHL API) gets model probabilities from M.build (current team ratings, rest,
travel, rolling home/tie environment) with each team's goalie = start-share-weighted blend of its goalies' current
career+form ratings. Per simulation each team gets a strength shock (logit SD SHOCK) for injuries / regression.
Points: W=2, OTL=1. Playoffs: top 3 per division + 2 wild cards per conference; ties broken by regulation wins then
random.  Current points/standings come from the NHL standings API.
  python3 nhl/src/season_sim.py   -> nhl/reports/season_sim.md + nhl/paper/season_board_<date>.csv
"""
import json
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(ROOT.parent / "src"))
import model as M  # noqa: E402
import probs  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0"}
KAPI = "https://api.elections.kalshi.com/trade-api/v2"
SEASON, NSIM, SHOCK = "20262027", 20000, 0.15
FIX = {"LA": "LAK", "NJ": "NJD", "SJ": "SJS", "TB": "TBL"}


def j(url):
    import time
    for k in range(8):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60))
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == 7:
                raise
            time.sleep(2 * (k + 1))


def standings():
    st = j("https://api-web.nhle.com/v1/standings/now")["standings"]
    return pd.DataFrame([dict(team=s["teamAbbrev"]["default"], conf=s["conferenceAbbrev"], div=s["divisionName"],
                              pts=s["points"], gp=s["gamesPlayed"], rw=s.get("regulationWins", 0)) for s in st])


def remaining(teams):
    rows = {}
    for t in teams:
        for g in j(f"https://api-web.nhle.com/v1/club-schedule-season/{t}/{SEASON}").get("games", []):
            if g.get("gameType") == 2 and g.get("gameState") in ("FUT", "PRE"):
                rows[g["id"]] = dict(game=g["id"], season=int(SEASON), date=g["gameDate"], start=g["startTimeUTC"],
                                     home=g["homeTeam"]["abbrev"], away=g["awayTeam"]["abbrev"])
    return pd.DataFrame(rows.values()).sort_values(["date", "game"])


def game_probs(rem):
    games = pd.read_parquet(ROOT / "data/games.parquet")
    played = games.dropna(subset=["home_goals"])
    new = rem.assign(home_goals=np.nan, away_goals=np.nan, reg_home=np.nan, reg_away=np.nan, last_period="REG",
                     home_goalie=None, away_goalie=None, home_pp=0, away_pp=0)
    new = new[~new.game.isin(games.game)]
    orig = games.copy()
    pd.concat([games, new]).to_parquet(ROOT / "data/games.parquet")
    try:
        pr = json.load(open(ROOT / "data/model_params.json"))
        g, s = M.build(pr["params"])
    finally:
        orig.to_parquet(ROOT / "data/games.parquet")
    last = g[g.game.isin(played.game)].iloc[-1]
    g = g[g.game.isin(new.game)].reset_index(drop=True)
    g["roll_home"], g["roll_tie"] = last.roll_home, last.roll_tie        # environment as of the last played game
    for c in [c for c in g.columns if c.endswith("_missing_xg")]:
        g[c] = 0.0                                                         # nobody known missing in future games
    # goalie: start-share-weighted current rating over each team's last 15 games
    rate = M.goalie_now(s, pr["params"]["gk"], pr["params"].get("gk_hl"))
    gk = {}
    for t in set(g.home) | set(g.away):
        z = played[(played.home == t) | (played.away == t)].sort_values("date").tail(15)
        gl = pd.Series([r.home_goalie if r.home == t else r.away_goalie for r in z.itertuples()]).value_counts(normalize=True)
        gk[t] = float(sum(sh * rate.get(k, 0.0) for k, sh in gl.items()))
    g["h_gk"] = g.home.map(gk).fillna(0.0); g["a_gk"] = g.away.map(gk).fillna(0.0)
    th = np.array(pr.get("theta_full", pr["theta"])); act = pr.get("active", [])
    lh, la = M.lambdas(g, th[:5], list(zip(act, th[7:])))
    p_home, p_tie, _ = M.outcome_probs(lh, la, th[5] * (g.roll_tie.values / 0.21), th[6])
    g["p_home"], g["p_tie"], g["ot_home"] = p_home, p_tie, th[6]
    return g[["game", "date", "home", "away", "p_home", "p_tie", "ot_home"]], gk


def simulate(st, gp):
    teams = list(st.team); ix = {t: i for i, t in enumerate(teams)}
    rng = np.random.default_rng(11)
    P = np.tile(st.pts.values.astype(float), (NSIM, 1)); RW = np.tile(st.rw.values.astype(float), (NSIM, 1))
    shock = rng.normal(0, SHOCK, (NSIM, len(teams)))
    hi, ai = gp.home.map(ix).values, gp.away.map(ix).values
    ok = ~(np.isnan(hi.astype(float)) | np.isnan(ai.astype(float)))
    gp = gp[ok]; hi, ai = hi[ok].astype(int), ai[ok].astype(int)
    for k, r in enumerate(gp.itertuples()):
        pw = r.p_home; pt = r.p_tie
        p_reg_h = pw - pt * r.ot_home; p_reg_a = 1 - pw - pt * (1 - r.ot_home)
        lo = np.log(p_reg_h / p_reg_a) + shock[:, hi[k]] - shock[:, ai[k]]
        share_h = 1 / (1 + np.exp(-lo))
        u = rng.random(NSIM)
        reg = u < (1 - pt); hw_reg = reg & (rng.random(NSIM) < share_h)
        aw_reg = reg & ~hw_reg
        ot = ~reg; hw_ot = ot & (rng.random(NSIM) < r.ot_home)
        P[:, hi[k]] += 2 * (hw_reg | hw_ot) + 1 * (ot & ~hw_ot)
        P[:, ai[k]] += 2 * (aw_reg | (ot & ~hw_ot)) + 1 * hw_ot
        RW[:, hi[k]] += hw_reg; RW[:, ai[k]] += aw_reg
    key = P + RW / 1000 + rng.random(P.shape) / 1e6
    out = {"playoff": np.zeros(len(teams)), "div": np.zeros(len(teams)), "pres": np.zeros(len(teams))}
    out["pres"] = np.bincount(key.argmax(1), minlength=len(teams)) / NSIM
    for conf, zc in st.groupby("conf"):
        cidx = [ix[t] for t in zc.team]
        made = np.zeros((NSIM, len(teams)), bool)
        for dv, zd in zc.groupby("div"):
            didx = np.array([ix[t] for t in zd.team])
            order = np.argsort(-key[:, didx], axis=1)
            top3 = didx[order[:, :3]]
            out["div"][didx] += np.bincount(didx[order[:, 0]], minlength=len(teams))[didx] / NSIM
            made[np.arange(NSIM)[:, None], top3] = True
        cidx = np.array(cidx)
        kk = np.where(made[:, cidx], -np.inf, key[:, cidx])
        wc = cidx[np.argsort(-kk, axis=1)[:, :2]]
        made[np.arange(NSIM)[:, None], wc] = True
        out["playoff"] += made.mean(0)
    res = pd.DataFrame(out, index=teams)
    res["mean_pts"] = P.mean(0); res["p10"] = np.percentile(P, 10, 0); res["p90"] = np.percentile(P, 90, 0)
    return res


def kalshi(series):
    d = j(f"{KAPI}/events?series_ticker={series}&status=open&with_nested_markets=true&limit=200")
    return [(e["event_ticker"], m) for e in d.get("events", []) for m in e.get("markets", [])]


def main():
    st = standings()
    cache = ROOT / f"data/season_sim_{date.today():%Y%m%d}.parquet"
    if cache.exists():
        res = pd.read_parquet(cache); gp = pd.read_parquet(cache.with_suffix(".games.parquet"))
    else:
        rem = remaining(st.team)
        gp, gk = game_probs(rem)
        res = simulate(st, gp)
        res.to_parquet(cache); gp.to_parquet(cache.with_suffix(".games.parquet"))
    rows = []
    for series, key in (("KXNHLPLAYOFF", "playoff"), ("KXNHLATLANTIC", "div"), ("KXNHLMETROPOLITAN", "div"),
                        ("KXNHLCENTRAL", "div"), ("KXNHLPACIFIC", "div"), ("KXNHLPRES", "pres")):
        for ev, m in kalshi(series):
            code = m["ticker"].split("-")[-1]
            t = {v: k for k, v in FIX.items()}.get(code, code)
            t = t if t in res.index else FIX.get(t, t)
            if t not in res.index:
                continue
            b, a = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
            p = float(res.loc[t, key])
            rows.append(dict(market=series, team=t, fair=round(p, 3), bid=b, ask=a, vol=float(m.get("volume_fp") or 0), ticker=m["ticker"]))
    bd = pd.DataFrame(rows)
    fee = lambda x: float(probs.kalshi_fee(x))
    bd = bd[(bd.ask > 0) & (bd.ask < 1)]
    bd["edge_yes"] = bd.fair - bd.ask - bd.ask.map(fee)
    bd["edge_no"] = (1 - bd.fair) - (1 - bd.bid) - (1 - bd.bid).map(fee)
    bd["best"] = bd[["edge_yes", "edge_no"]].max(axis=1)
    bd = bd.sort_values("best", ascending=False)
    (ROOT / "paper").mkdir(exist_ok=True)
    bd.to_csv(ROOT / f"paper/season_board_{date.today():%Y%m%d}.csv", index=False)
    tab = st.set_index("team").join(res.rename(columns={"div": "p_div"})).sort_values("mean_pts", ascending=False)
    md = [f"# NHL season sim ({date.today()}): {len(gp)} remaining games, {NSIM} sims, team shock SD {SHOCK} (logit)", "",
          tab[["conf", "div", "gp", "pts", "mean_pts", "p10", "p90", "playoff", "p_div", "pres"]].round(3).to_markdown(), "",
          "## Board vs Kalshi (taker fees)", "", bd.head(30).round(3).to_markdown(index=False)]
    (ROOT / "reports/season_sim.md").write_text("\n".join(md)); print("\n".join(md))


if __name__ == "__main__":
    main()
