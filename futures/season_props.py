"""Season-long NFL player prop sims vs Kalshi (KXNFLSEASON{RSHYDS,RECYDS,PASSYDS,RSHTD,RECTD,PASSTDS}).

Per player & stat:
  so_far      = season total through the latest nflverse week
  per-game    = 0.5 * EWM(half-life 4 games) + 0.5 * season mean over games played
  game draws  = bootstrap of his own game log, rescaled to the per-game mean (keeps his boom/bust shape);
                TDs: Poisson(per-game mean) instead
  role shock  = season-level multiplier, lognormal sd 0.15 (usage / role / QB changes)
  availability= healthy players: 6% injury hazard per game, injury lasts 1 + Geometric(mean 1.5) more games;
                players who missed their team's last game are flagged 'possibly injured' and NOT priced
Remaining games = team's unplayed regular-season games (nflverse schedule).
Edge = sim P - (ask + fee) for YES, (1 - P) - ((1 - bid) + fee) for NO. No historical backtest exists for these
markets (Kalshi keeps ~2 months), so treat as model opinion, sized small.
  python3 futures/season_props.py <stats_player_week_2026.parquet> <nflverse games.csv>
"""
import json
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import probs  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = {"KXNFLSEASONRSHYDS": "rushing_yards", "KXNFLSEASONRECYDS": "receiving_yards", "KXNFLSEASONPASSYDS": "passing_yards",
          "KXNFLSEASONRSHTD": "rushing_tds", "KXNFLSEASONRECTD": "receiving_tds", "KXNFLSEASONPASSTDS": "passing_tds"}
NSIM, HAZ, ROLE_SD = 20000, 0.06, 0.15
# volume x efficiency decomposition; efficiency (per carry/target/attempt) shrunk toward the position average with
# K pseudo-opportunities. K tuned on 2026 weeks 1-7 -> 8-12 per-game RMSE (receiving TDs: 0.32 -> 0.25).
SHRINK = {"rushing_yards": ("carries", 50), "receiving_yards": ("targets", 20), "passing_yards": ("attempts", 0),
          "rushing_tds": ("carries", 100), "receiving_tds": ("targets", 300), "passing_tds": ("attempts", 150)}


def nm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"[^a-z]", "", s)


def get(u):
    for a in range(8):
        try:
            return json.load(urllib.request.urlopen(u, timeout=40))
        except Exception:
            time.sleep(3 * (a + 1))
    return {}


def markets():
    out = []
    for s, stat in SERIES.items():
        cur = ""
        for _ in range(5):
            d = get(f"{API}/markets?series_ticker={s}&status=open&limit=1000" + (f"&cursor={cur}" if cur else ""))
            for m in d.get("markets", []):
                line = re.search(r"record ([\d,]+)\+", m.get("title", ""))
                if line:
                    out.append(dict(series=s, stat=stat, player=m.get("yes_sub_title"), line=int(line.group(1).replace(",", "")),
                                    bid=float(m.get("yes_bid_dollars") or 0), ask=float(m.get("yes_ask_dollars") or 0),
                                    vol=float(m.get("volume_fp") or 0), ticker=m["ticker"]))
            cur = d.get("cursor")
            if not cur or not d.get("markets"):
                break
        time.sleep(0.3)
    return pd.DataFrame(out)


def main(stats_path, games_path):
    st = pd.read_parquet(stats_path)
    st = st[st.season_type == "REG"]
    g = pd.read_csv(games_path, low_memory=False)
    g = g[(g.season == 2026) & (g.game_type == "REG")]
    rem = g[g.result.isna()]
    played_team_weeks = set(zip(st.team, st.week))
    # a team's unplayed games = schedule games without a result AND not already in the stats file
    rem_n = {}
    for t in set(g.home_team) | set(g.away_team):
        r = rem[(rem.home_team == t) | (rem.away_team == t)]
        rem_n[t] = int(sum((t, w) not in played_team_weeks for w in r.week))
    last_week = st.groupby("team").week.max().to_dict()
    mk = markets()
    rng = np.random.default_rng(7)
    st["key"] = st.player_display_name.map(nm)
    rows = []
    for (key, stat), grp in mk.assign(key=mk.player.map(nm)).groupby(["key", "stat"]):
        p = st[st.key == key]
        if p.empty:
            continue
        # same-name players: keep the one with the most production in this stat (e.g. two Justin Jeffersons)
        pid = p.groupby("player_id")[stat].sum().idxmax()
        p = p[p.player_id == pid].sort_values("week")
        team = p.team.iloc[-1]
        log = p[stat].fillna(0).values.astype(float)
        so_far = log.sum()
        missed_last = p.week.iloc[-1] < last_week.get(team, 0)
        n_left = rem_n.get(team, 0)
        if len(log) < 3:
            continue
        w = 0.5 ** ((len(log) - 1 - np.arange(len(log))) / 4)
        vcol, K = SHRINK[stat]
        vol = p[vcol].fillna(0).values.astype(float)
        vol_pg = 0.5 * np.sum(w * vol) / w.sum() + 0.5 * vol.mean()      # recent-weighted usage
        pos = p.position.iloc[-1]
        peer = st[st.position == pos]
        prior_eff = peer[stat].sum() / max(peer[vcol].sum(), 1)
        eff = (log.sum() + K * prior_eff) / (vol.sum() + K) if vol.sum() + K > 0 else prior_eff
        mu = vol_pg * eff
        tot = np.full(NSIM, so_far)
        role = np.exp(rng.normal(-ROLE_SD ** 2 / 2, ROLE_SD, NSIM))
        avail = np.ones((NSIM, n_left), bool)
        out_left = np.zeros(NSIM, int)
        for k in range(n_left):
            hurt = (out_left == 0) & (rng.random(NSIM) < HAZ)
            out_left = np.where(hurt, 1 + rng.geometric(1 / 2.5, NSIM), out_left)
            avail[:, k] = out_left == 0
            out_left = np.maximum(out_left - 1, 0)
        for k in range(n_left):
            if "tds" in stat:
                draw = rng.poisson(mu * role)
            else:
                base = log.mean() if log.mean() > 0 else 1.0
                draw = rng.choice(log, NSIM) / base * mu * role
            tot = tot + draw * avail[:, k]
        for r in grp.itertuples():
            pf = float((tot >= r.line).mean())
            ey = pf - (r.ask + float(probs.kalshi_fee(r.ask))) if 0 < r.ask < 1 else np.nan
            en = (1 - pf) - ((1 - r.bid) + float(probs.kalshi_fee(1 - r.bid))) if 0 < r.bid < 1 else np.nan
            rows.append(dict(ticker=r.ticker, player=r.player, team=team, stat=stat.replace("_", " "), line=f"{r.line}+", so_far=int(so_far),
                             games=len(log), left=n_left, per_game=round(mu, 1), proj=round(float(np.median(tot)), 0),
                             fair=round(pf, 3), bid=r.bid, ask=r.ask, spread=round(r.ask - r.bid, 2),
                             edge_yes=round(ey, 3), edge_no=round(en, 3), vol=int(r.vol),
                             flag="POSSIBLY INJURED (missed last game)" if missed_last else ""))
    d = pd.DataFrame(rows)
    d["best"] = np.where(d.edge_yes.fillna(-9) >= d.edge_no.fillna(-9), "YES", "NO")
    d["edge"] = d[["edge_yes", "edge_no"]].max(axis=1)
    d = d.sort_values("edge", ascending=False)
    d.to_csv(ROOT / "futures/season_props_board.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 30)
    cols = ["player", "team", "stat", "line", "so_far", "left", "per_game", "proj", "fair", "bid", "ask", "best", "edge", "vol"]
    ok = d[(d.flag == "") & (d.spread <= 0.10) & (d.vol >= 500)]
    print(f"{len(d)} priced; {len(ok)} healthy with spread <= 10c and volume >= $500")
    print(ok[ok.edge >= 0.05][cols].head(30).to_string(index=False))
    print("\nflagged (missed last game) with big 'edges' — likely injury, not value:")
    print(d[(d.flag != "") & (d.edge >= 0.1)][cols].head(8).to_string(index=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
