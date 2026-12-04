"""Leak-safe backtest of the whole-game simulator against Kalshi pre-game NFL prop quotes (2026 season).

For every Kalshi game in eda/data/KXNFL*.parquet (147 games): simulate with plays strictly before the game date,
closing spread/total (nflverse), actives = players with offensive snaps (inactives are public ~90 min pre-kick),
QB = that game's main passer. Compare P(stat >= line) with the Kalshi pre-game mid on every quoted rung.
  python3 src/gsim/backtest.py run [max_games]   -> data/gsim_bt.parquet
  python3 src/gsim/backtest.py report             -> reports/gsim_backtest.md
"""
import math
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from data import snaps  # noqa: E402
from sim import Sim  # noqa: E402

SERIES = {"KXNFLRECYDS": "recyds", "KXNFLREC": "rec", "KXNFLRSHYDS": "rshyds", "KXNFLPASSYDS": "passyds",
          "KXNFLPASSTDS": "passtd", "KXNFLTD": "td", "KXNFLRRYDS": "rryds"}
CODE = {"LAR": "LA", "JAC": "JAX"}
OUT = ROOT / "data/gsim_bt.parquet"


def nm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", s)
    return re.sub(r"[^a-z]", "", s)


def fee(p):
    return math.ceil(round(0.07 * p * (1 - p) * 100, 6)) / 100


def quotes():
    q = []
    for s, st in SERIES.items():
        d = pd.read_parquet(ROOT / f"eda/data/{s}.parquet")
        d = d[d.bid.notna() & d.ask.notna() & (d.ask > d.bid) & (d.bid > 0) & (d.ask < 1) & d.result.isin(["yes", "no"])]
        d = d.assign(stat=st, k=np.ceil(d.floor.astype(float)).astype(int), who=d["sub"].str.split(":").str[0].str.strip(),
                     won=(d.result == "yes").astype(int), mid=(d.bid + d.ask) / 2)
        q.append(d[["series", "event", "ticker", "stat", "who", "k", "bid", "ask", "mid", "won"]])
    q = pd.concat(q, ignore_index=True)
    q["code"] = q.event.str.split("-").str[1]
    return q


def match_games(q, games):
    games = games[games.season == 2026].copy(); games["gd"] = pd.to_datetime(games.gameday)
    out = {}
    for code in q.code.unique():
        dt = pd.to_datetime(code[:7], format="%y%b%d"); teams = code[7:]
        for g in games[(games.gd - dt).abs() <= pd.Timedelta(days=1)].itertuples():
            a = {v: k for k, v in CODE.items()}.get(g.away_team, g.away_team); h = {v: k for k, v in CODE.items()}.get(g.home_team, g.home_team)
            if teams == a + h:
                out[code] = g
    return out


def run(max_games=None):
    q = quotes(); games = pd.read_csv(ROOT / "data/games.csv")
    gm = match_games(q, games)
    sn = snaps(); sn = sn[(sn.season == 2026) & (sn.offense_snaps > 0)]
    S = Sim()
    rows, t0 = [], time.time()
    codes = sorted(gm, key=lambda c: gm[c].gameday)[: max_games or None]
    print(f"{len(q):,} quotes, {q.code.nunique()} games, matched {len(gm)}")
    for i, code in enumerate(codes):
        g = gm[code]
        act_pfr = sn[sn.game_id == g.game_id].pfr_player_id
        actives = {S.pfr2gsis.get(x) for x in act_pfr} - {None}
        pg = S.p[S.p.game_id == g.game_id]
        qbs = {t: pg[(pg.posteam == t) & pg.is_db].passer_player_id.value_counts().index[0]
               for t in (g.home_team, g.away_team) if len(pg[(pg.posteam == t) & pg.is_db])}
        try:
            res, _ = S.game(g.home_team, g.away_team, g.spread_line, g.total_line, g.gameday, actives, qbs, N=4000, seed=i)
        except Exception as e:
            print("fail", code, repr(e)[:120]); continue
        by_name = {}
        for pid in res:
            by_name.setdefault(nm(S.name.get(pid, "")), pid)
        for r in q[q.code == code].itertuples():
            pid = by_name.get(nm(r.who))
            if pid is None or r.stat not in res[pid]:
                continue
            p = float((res[pid][r.stat] >= r.k).mean())
            rows.append(dict(code=code, game_id=g.game_id, week=g.week, ticker=r.ticker, stat=r.stat, who=r.who, k=r.k,
                             bid=r.bid, ask=r.ask, mid=r.mid, won=r.won, model=p))
        if i % 10 == 0:
            print(f"{i + 1}/{len(codes)} {code} rows {len(rows):,} {time.time() - t0:.0f}s", flush=True)
    d = pd.DataFrame(rows); d.to_parquet(OUT); print("saved", len(d))


def ll(p, y):
    p = np.clip(p, 0.01, 0.99)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def boot(d, col, n=2000, seed=0):
    g = d.groupby("game_id")[col].agg(["sum", "count"])
    rng = np.random.default_rng(seed); ids = np.arange(len(g)); s, c = g["sum"].values, g["count"].values
    r = [s[i].sum() / c[i].sum() for i in (rng.choice(ids, len(ids)) for _ in range(n))]
    return np.percentile(r, [2.5, 97.5])


def report():
    d = pd.read_parquet(OUT)
    d["blend"] = 1 / (1 + np.exp(-(0.5 * np.log(np.clip(d.model, .01, .99) / (1 - np.clip(d.model, .01, .99))) +
                                   0.5 * np.log(d.mid / (1 - d.mid)))))
    md = ["# Whole-game simulator vs Kalshi NFL props (2026, leak-safe)", "",
          f"{len(d):,} quoted rungs, {d.game_id.nunique()} games, weeks {d.week.min()}-{d.week.max()}. "
          "Log-loss / Brier: lower is better. `mid` = Kalshi pre-game mid.", ""]
    rows = []
    for st, x in [("ALL", d)] + list(d.groupby("stat")):
        rows.append(dict(stat=st, n=len(x), ll_kalshi=ll(x.mid, x.won), ll_model=ll(x.model, x.won), ll_blend=ll(x.blend, x.won),
                         brier_kalshi=float(((x.mid - x.won) ** 2).mean()), brier_model=float(((x.model - x.won) ** 2).mean()),
                         model_mean=x.model.mean(), mid_mean=x.mid.mean(), hit=x.won.mean()))
    md += [pd.DataFrame(rows).round(4).to_markdown(index=False), ""]
    # betting at the touch, fees included
    bets = []
    for thr in (0.03, 0.05, 0.08, 0.12):
        for side in ("YES", "NO"):
            if side == "YES":
                x = d[d.model - d.ask - d.ask.map(fee) > thr].copy(); x["pnl"] = x.won - x.ask - x.ask.map(fee)
            else:
                x = d[(1 - d.model) - (1 - d.bid) - (1 - d.bid).map(fee) > thr].copy(); x["pnl"] = (1 - x.won) - (1 - x.bid) - (1 - x.bid).map(fee)
            if len(x) < 20:
                continue
            x["cost"] = np.where(side == "YES", x.ask, 1 - x.bid)
            x["roi"] = x.pnl / x.cost
            lo, hi = boot(x, "pnl")
            bets.append(dict(min_edge=thr, side=side, bets=len(x), games=x.game_id.nunique(), avg_pnl_c=round(100 * x.pnl.mean(), 2),
                             ci95_c=f"[{100 * lo:+.1f}, {100 * hi:+.1f}]", roi=round(x.pnl.sum() / x.cost.sum(), 3)))
    md += ["## Betting the model's disagreements (taker, Kalshi fees, CI clustered by game)", "",
           pd.DataFrame(bets).to_markdown(index=False), "",
           "## Calibration (model bins)", ""]
    d["bin"] = pd.cut(d.model, [0, .05, .15, .3, .5, .7, .85, .95, 1])
    md += [d.groupby("bin", observed=True).agg(n=("won", "size"), model=("model", "mean"), kalshi_mid=("mid", "mean"),
                                               actual=("won", "mean")).round(3).to_markdown(), ""]
    (ROOT / "reports/gsim_backtest.md").write_text("\n".join(md)); print("\n".join(md))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else None)
    else:
        report()
