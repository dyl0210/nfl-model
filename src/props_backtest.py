"""Backtest the rushing-yards simulator against REAL historical prop lines (The Odds API).

  ODDS_API_KEY=... python3 src/props_backtest.py fetch 2025   # ~10 credits per game, cached
  python3 src/props_backtest.py run                           # backtest -> reports/props_backtest.md

Lines: snapshot 2 hours before each kickoff, US books, market player_rush_yds.
For each player-line we use the consensus (median) line and the best over/under price.
The simulator only uses games before that game (no look-ahead). Bets graded on actual yards.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))
import props_sim as ps  # noqa: E402
from odds_history import NAMES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/props_raw"
API = "https://api.the-odds-api.com/v4/historical/sports/americanfootball_nfl"


def get(url, params):
    q = urllib.parse.urlencode(dict(apiKey=os.environ["ODDS_API_KEY"], **params))
    with urllib.request.urlopen(f"{url}?{q}", timeout=60) as r:
        return json.loads(r.read()), r.headers.get("x-requests-remaining")


def fetch(season):
    RAW.mkdir(parents=True, exist_ok=True)
    g = pd.read_csv(ROOT / "data/games.csv")
    g = g[(g.season == season) & (g.game_type == "REG") & g.result.notna()]
    g["gameday"] = pd.to_datetime(g.gameday)
    for (s, w), wk in g.groupby(["season", "week"]):
        evf = RAW / f"events_{s}_{w}.json"
        if not evf.exists():
            ts = (wk.gameday.min() - pd.Timedelta(days=2)).strftime("%Y-%m-%dT18:00:00Z")
            ev, rem = get(f"{API}/events", dict(date=ts))
            evf.write_text(json.dumps(ev))
        events = json.loads(evf.read_text()).get("data", [])
        for e in events:
            h, a = NAMES.get(e["home_team"]), NAMES.get(e["away_team"])
            m = wk[(wk.home_team == h) & (wk.away_team == a)]
            if m.empty:
                continue
            gid = m.game_id.iloc[0]
            f = RAW / f"{gid}.json"
            if f.exists():
                continue
            ts = (pd.Timestamp(e["commence_time"]) - pd.Timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
            try:
                d, rem = get(f"{API}/events/{e['id']}/odds",
                             dict(date=ts, regions="us", markets="player_rush_yds", oddsFormat="american"))
            except urllib.error.HTTPError as err:
                print(gid, "error", err.code); continue
            f.write_text(json.dumps(d))
            print(gid, f"credits left {rem}", flush=True)


def load_lines():
    rows = []
    for f in RAW.glob("*_*_*.json"):
        if f.name.startswith("events_"):
            continue
        d = json.loads(f.read_text()).get("data", {})
        for b in d.get("bookmakers", []):
            for m in b.get("markets", []):
                for o in m["outcomes"]:
                    rows.append(dict(game_id=f.stem, book=b["key"], player=o.get("description"),
                                     side=o["name"].lower(), point=o.get("point"), price=o.get("price")))
    x = pd.DataFrame(rows)
    # consensus line per player = median over books of the book's line; best price at that line
    out = []
    for (gid, pl), g in x.groupby(["game_id", "player"]):
        line = g.groupby("book").point.median().median()
        at = g[g.point == line]
        ov, un = at[at.side == "over"].price, at[at.side == "under"].price
        if ov.empty or un.empty:
            continue
        out.append(dict(game_id=gid, player=pl, line=line, best_over=ov.max(), best_under=un.max(),
                        med_over=ov.median(), med_under=un.median(), n_books=g.book.nunique()))
    return pd.DataFrame(out)


def implied(o):
    return 100 / (o + 100) if o > 0 else -o / (-o + 100)


def run():
    lines = load_lines()
    r = ps.rushes(); pg = ps.player_games(r); team = ps.context(r)
    lg = r.groupby("season").rushing_yards.mean()
    b_script = ps.fit_script(team[team.game_date < "2025-01-01"])
    opp_cache = {}
    for t, x in team.groupby("defteam"):
        x = x.sort_values("game_date")
        opp_cache[t] = (x.game_date.values, x.ypc.ewm(halflife=6).mean().shift(1).values)
    sp = pd.read_csv(ROOT / "data/games.csv").set_index("game_id")
    pools = {pid: x.sort_values("game_date") for pid, x in r.groupby("rusher_player_id")}
    # name mapping: "Jaylen Warren" -> "J.Warren" among players in that game
    res = []
    for L in lines.itertuples():
        if L.game_id not in sp.index:
            continue
        gm = sp.loc[L.game_id]
        parts = L.player.replace(".", "").split()
        abbr = f"{parts[0][0]}.{parts[-1]}" if len(parts) >= 2 else L.player
        if parts[-1] in ("Jr", "Sr", "II", "III", "IV") and len(parts) >= 3:
            abbr = f"{parts[0][0]}.{parts[-2]}"
        cand = pg[(pg.rusher_player_name == abbr) & pg.posteam.isin([gm.home_team, gm.away_team])
                  & (pg.season >= gm.season - 1)]
        if cand.empty:
            continue
        pid, tm = cand.rusher_player_id.iloc[-1], cand.posteam.iloc[-1]
        opp = gm.away_team if tm == gm.home_team else gm.home_team
        date = str(gm.gameday)
        st = ps.player_state(pg, pid, date)
        if st is None:
            continue
        hist = pools[pid]
        hist = hist[hist.game_date < date].rushing_yards.values[-ps.N_CARRIES:]
        if len(hist) < 30 or hist.mean() <= 0:
            continue
        ts = gm.spread_line if tm == gm.home_team else -gm.spread_line
        car_mu = max(st["car_ew"] + b_script * 0.5 * (ts if pd.notna(ts) else 0) * st["car_ew"] / 22, 1.0)
        dates, vals = opp_cache[opp]
        i = int(np.searchsorted(dates, date))
        lgy = lg.loc[gm.season]
        oy = vals[i] if i < len(vals) and not np.isnan(vals[i]) else lgy
        target = (0.5 * hist.mean() + 0.5 * lgy) * (1 + 0.5 * (oy / lgy - 1))
        c, tot = ps.simulate(car_mu, hist, target / hist.mean(), 2.5, 8000)
        actual = pg[(pg.game_id == L.game_id) & (pg.rusher_player_id == pid)].yds
        # player listed but no carries recorded: props are void if inactive; count 0 if he played
        if actual.empty:
            continue
        p_over = (tot > L.line).mean()
        res.append(dict(game_id=L.game_id, week=gm.week, player=L.player, pid=pid, line=L.line,
                        best_over=L.best_over, best_under=L.best_under, med_over=L.med_over,
                        med_under=L.med_under, p_over=p_over, sim_median=np.median(tot),
                        actual=float(actual.iloc[0]),
                        mkt_p_over=implied(L.med_over) / (implied(L.med_over) + implied(L.med_under))))
    d = pd.DataFrame(res)
    # RBs/FBs only. QB rushing props include scrambles, which this simulator excludes
    # (it models designed runs), so QB rows were guaranteed "unders" — a bug, not an edge.
    pl = pd.read_parquet(ROOT / "data/players.parquet")
    pos = pl.set_index("gsis_id")["position"].to_dict() if "gsis_id" in pl else {}
    d["pos"] = d.pid.map(pos)
    print("positions before filter:", d.pos.value_counts(dropna=False).to_dict())
    d = d[d.pos.isin(["RB", "FB"])].copy()
    d.to_csv(ROOT / "reports/props_backtest_rows.csv", index=False)
    d["over_hit"] = (d.actual > d.line).astype(float)
    md = ["# Rushing-yards props: simulator vs real lines (2025 regular season)", "",
          f"{len(d)} player-games with a consensus line (median of US books, ~2h before kickoff).", "",
          f"- Over hit rate at the consensus line: {d.over_hit.mean():.3f} (market-implied {d.mkt_p_over.mean():.3f})",
          f"- Sim median vs line: mean difference {np.mean(d.sim_median - d.line):+.1f} yds",
          f"- Brier on over/under: sim {np.mean((d.p_over - d.over_hit) ** 2):.4f}, market (no-vig) "
          f"{np.mean((d.mkt_p_over - d.over_hit) ** 2):.4f}, coin flip 0.2500",
          f"- Line MAE vs actual {np.abs(d.line - d.actual).mean():.1f}; sim median MAE {np.abs(d.sim_median - d.actual).mean():.1f}", ""]
    rows = []
    for edge_min in (0.03, 0.05, 0.08, 0.12):
        for side in ("over", "under", "both"):
            p = np.where(side == "under", 1 - d.p_over, d.p_over) if side != "both" else None
            if side == "both":
                ev_o = d.p_over - d.best_over.map(implied)
                ev_u = (1 - d.p_over) - d.best_under.map(implied)
                take_o, take_u = ev_o >= edge_min, (ev_u >= edge_min) & ~(ev_o >= edge_min)
            else:
                pr = d.best_over if side == "over" else d.best_under
                ev = p - pr.map(implied)
                take_o = (ev >= edge_min) if side == "over" else pd.Series(False, index=d.index)
                take_u = (ev >= edge_min) if side == "under" else pd.Series(False, index=d.index)
            pnl = []
            for tk, s_, pr in ((take_o, "over", d.best_over), (take_u, "under", d.best_under)):
                sel = d[tk]
                win = (sel.actual > sel.line) if s_ == "over" else (sel.actual < sel.line)
                push = sel.actual == sel.line
                pay = pr[tk].map(lambda o: o / 100 if o > 0 else 100 / -o)
                pnl += list(np.where(push, 0, np.where(win, pay, -1)))
            pnl = np.array(pnl)
            n = len(pnl); w = int((pnl > 0).sum())
            rows.append(dict(min_edge=edge_min, side=side, bets=n, win_pct=w / max(n, 1),
                             roi=pnl.mean() if n else np.nan,
                             ci95=1.96 * pnl.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan,
                             p_profit=stats.ttest_1samp(pnl, 0).pvalue / 2 if n > 2 and pnl.mean() > 0 else 1.0))
    md += ["## Betting the simulator's edges at the best available price",
           pd.DataFrame(rows).round(4).to_markdown(index=False), "",
           "Edges are model probability − implied probability of the best price. 12 configs tested: "
           "multiply p-values by 12 for a Bonferroni bar.", ""]
    (ROOT / "reports/props_backtest.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        fetch(int(sys.argv[2]))
    else:
        run()
