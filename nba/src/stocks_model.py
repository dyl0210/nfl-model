"""NBA steals / blocks model vs Kalshi (KXNBASTL / KXNBABLK), leak-free backtest + tonight's board.

Projection for a player before a game uses ONLY his earlier games this season:
  minutes  = 0.6 * EWM(span 5) of minutes in games he played + 0.4 * season average (played games)
  rate/min = (his stl + K * league_rate) / (his minutes + K)          (empirical-Bayes shrinkage, K tuned)
  count    ~ Negative binomial with mean rate * minutes, size R (tuned)
K and R are tuned on player-games before the DEV/HOLD split (log-loss of P(count >= k) for k = 1..4), never on Kalshi.
Kalshi comparison: pre-game quotes from eda/data (~30 min before tip). DEV = games before Nov 16, HOLD = after (scored once).
  python3 nba/src/stocks_model.py backtest
  python3 nba/src/stocks_model.py live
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
from scipy import stats
from scipy.stats import nbinom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src"))
import probs  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
K2E = {"GSW": "GS", "NOP": "NO", "NYK": "NY", "SAS": "SA", "UTA": "UTAH", "WAS": "WSH"}
SPLIT = pd.Timestamp("2026-11-16", tz="UTC")
STAT = {"KXNBASTL": "stl", "KXNBABLK": "blk"}
OPP_K, OPP_A = 10, 0.5     # opponent-factor shrinkage (pseudo-games) and exponent; chosen on DEV player-games


def norm(n):
    n = unicodedata.normalize("NFKD", str(n)).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", n)
    return re.sub(r"[^a-z]", "", n)


def features(box):
    """Pre-game cumulative stats per player-game (shifted: only earlier games)."""
    b = box.sort_values("date").copy()
    b["played"] = (~b.dnp) & (b["min"] > 0)
    g = b.groupby("player")
    for c in ("min", "stl", "blk"):
        b[c] = b[c].fillna(0.0)
        b[f"cum_{c}"] = g[c].cumsum() - b[c]
    b["cum_games"] = g.played.cumsum() - b.played
    pm = b["min"].where(b.played)
    b["ewm_min"] = pm.groupby(b.player).transform(lambda x: x.shift().ewm(span=5, ignore_na=True).mean().ffill())
    b["avg_min"] = b.cum_min / b.cum_games.replace(0, np.nan)
    b["proj_min"] = 0.6 * b.ewm_min + 0.4 * b.avg_min
    # opponent factor: how many steals/blocks the OPPONENT has conceded per game before this game, vs league
    # (shrunk with OPP_K pseudo-games), raised to OPP_A. Turnover-prone opponents give up more steals.
    tg = b.groupby(["game", "team", "date"])[["stl", "blk"]].sum().reset_index()
    o = tg.merge(tg[["game", "team", "stl", "blk"]], on="game", suffixes=("", "_by_opp"))
    o = o[o.team != o.team_by_opp].sort_values("date")
    o["n"] = o.groupby("team").cumcount()
    for st in ("stl", "blk"):
        o[f"conc_{st}"] = o.groupby("team")[f"{st}_by_opp"].cumsum() - o[f"{st}_by_opp"]
        lg = o[f"{st}_by_opp"].mean()
        o[f"fac_{st}"] = (((o[f"conc_{st}"] + OPP_K * lg) / (o.n + OPP_K)) / lg) ** OPP_A
    fac = o[["game", "team", "fac_stl", "fac_blk"]].rename(columns={"team": "opp_team"})
    fac = fac.merge(o[["game", "team", "team_by_opp"]].rename(columns={"team": "opp_team", "team_by_opp": "team"}),
                    on=["game", "opp_team"])
    b = b.merge(fac, on=["game", "team"], how="left")
    b[["fac_stl", "fac_blk"]] = b[["fac_stl", "fac_blk"]].fillna(1.0)
    return b


def team_factors(b):
    """Current (all games so far) conceded factor per team, for tonight's projections."""
    tg = b.groupby(["game", "team"])[["stl", "blk"]].sum().reset_index()
    o = tg.merge(tg, on="game", suffixes=("", "_by_opp"))
    o = o[o.team != o.team_by_opp]
    out = {}
    for st in ("stl", "blk"):
        lg = o[f"{st}_by_opp"].mean()
        g = o.groupby("team")[f"{st}_by_opp"].agg(["sum", "count"])
        out[st] = ((((g["sum"] + OPP_K * lg) / (g["count"] + OPP_K)) / lg) ** OPP_A).to_dict()
    return out


def league_rate(b, stat, before):
    x = b[(b.date < before) & b.played]
    return x[stat].sum() / x["min"].sum()


def model_p(row, stat, k, K, R, lr):
    if not (row.proj_min > 0) or row.cum_games < 3:
        return np.nan
    rate = (getattr(row, f"cum_{stat}") + K * lr) / (row.cum_min + K)
    mu = rate * row.proj_min * getattr(row, f"fac_{stat}", 1.0)
    p = R / (R + mu)
    return float(nbinom.sf(k - 1, R, p))


def tune(b, stat):
    tr = b[(b.date < SPLIT) & b.played & (b.cum_games >= 3) & (b.proj_min > 0)]
    lr = league_rate(b, stat, SPLIT)
    best = None
    for K in (50, 100, 200, 400, 800):
        for R in (2, 4, 8, 20, 100):
            ll = 0.0
            rate = (tr[f"cum_{stat}"] + K * lr) / (tr.cum_min + K)
            mu = (rate * tr.proj_min * tr[f"fac_{stat}"]).values
            for k in (1, 2, 3, 4):
                pk = np.clip(nbinom.sf(k - 1, R, R / (R + mu)), 1e-4, 1 - 1e-4)
                y = (tr[stat].values >= k)
                ll += -np.mean(y * np.log(pk) + (1 - y) * np.log(1 - pk))
            if best is None or ll < best[0]:
                best = (ll, K, R)
    return best[1], best[2]


def kalshi_rows(series):
    d = pd.read_parquet(ROOT.parent / f"eda/data/{series}.parquet")
    d = d[d.result.isin(["yes", "no"]) & (d.bid > 0) & (d.ask < 1) & (d.ask > d.bid) & (d.ask - d.bid <= 0.10)].copy()
    d["player"] = d["sub"].str.split(":").str[0]
    d["k"] = d["sub"].str.extract(r"(\d+)\+")[0].astype(float)
    d["team"] = d.ticker.str.split("-").str[2].str.extract(r"^([A-Z]+?)[A-Z][A-Z]+\d")[0]
    d["date"] = pd.to_datetime(d.cutoff, unit="s", utc=True)
    d["won"] = (d.result == "yes").astype(float)
    d["mid"] = (d.bid + d.ask) / 2
    return d


def attach(d, b, stat, K, R):
    b = b.copy(); b["key"] = b.player.map(norm)
    b["day"] = b.date.dt.tz_convert("America/New_York").dt.date
    d = d.copy(); d["key"] = d.player.map(norm)
    d["day"] = (d.date + pd.Timedelta(hours=1)).dt.tz_convert("America/New_York").dt.date
    m = d.merge(b, on=["key", "day"], how="inner", suffixes=("", "_b"))
    lrs = {dd: league_rate(b, stat, pd.Timestamp(dd).tz_localize("America/New_York")) for dd in m.day.unique()}
    m["model"] = [model_p(r, stat, int(r.k), K, R, lrs[r.day]) for r in m.itertuples()]
    return m[m.model.notna()]


def bets(z, thr, kind):
    o = []
    for r in z.itertuples():
        if kind == "taker":
            for price, pp, w in ((r.ask, r.model, r.won), (1 - r.bid, 1 - r.model, 1 - r.won)):
                c = price + float(probs.kalshi_fee(price))
                if pp - c >= thr and 0.03 <= price <= 0.97:
                    o.append(dict(event=r.event, price=price, cost=c, won=w, pnl=w - c))
        else:   # maker NO: resting NO bid at 1 - ask, only where the model says the over is overpriced
            price = 1 - r.ask
            c = price + 0.0175 * price * (1 - price)
            if (1 - r.model) - c >= thr and 0.03 <= price <= 0.97:
                o.append(dict(event=r.event, price=price, cost=c, won=1 - r.won, pnl=(1 - r.won) - c))
    return pd.DataFrame(o)


def summ(t):
    if t.empty:
        return dict(bets=0)
    g = t.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
    rng = np.random.default_rng(0)
    idx = rng.integers(0, len(g), (1000, len(g)))
    bs = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
    return dict(bets=len(t), games=t.event.nunique(), win=t.won.mean(), avg_price=t.price.mean(),
                roi=t.pnl.sum() / t.cost.sum(), ci95=f"[{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]")


def backtest():
    b = features(pd.read_parquet(ROOT / "data/box.parquet"))
    md = ["# NBA steals / blocks model vs Kalshi (leak-free)", ""]
    params = {}
    for series, stat in STAT.items():
        K, R = tune(b, stat); params[stat] = (K, R)
        m = attach(kalshi_rows(series), b, stat, K, R)
        ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
        dev, hold = m[m.date < SPLIT], m[m.date >= SPLIT]
        md += [f"## {stat} (K={K}, R={R}; matched {len(m):,} Kalshi markets, DEV {len(dev):,} / HOLD {len(hold):,})",
               pd.DataFrame([dict(period=n, kalshi_mid=ll(z.mid, z.won), model=ll(z.model, z.won), avg_mid=z.mid.mean(),
                                  avg_model=z.model.mean(), hit=z.won.mean()) for n, z in (("DEV", dev), ("HOLD", hold))]
                            ).round(4).to_markdown(index=False), ""]
        lg = lambda q: np.log(np.clip(q, .01, .99) / (1 - np.clip(q, .01, .99)))
        from sklearn.linear_model import LogisticRegression
        lr = LogisticRegression(C=1.0).fit(np.column_stack([lg(dev.mid), lg(dev.model)]), dev.won)
        hold = hold.assign(blend=lr.predict_proba(np.column_stack([lg(hold.mid), lg(hold.model)]))[:, 1])
        md += [f"Blend weights [logit Kalshi, logit model] fit on DEV: {np.round(lr.coef_[0], 3).tolist()}; "
               f"HOLD log-loss blend {ll(hold.blend, hold.won):.4f} vs Kalshi {ll(hold.mid, hold.won):.4f}", ""]
        rows = []
        for kind in ("taker", "maker_NO"):
            for thr in (0.02, 0.04, 0.06, 0.10):
                rows.append(dict(kind=kind, thr=thr, period="DEV", **summ(bets(dev, thr, kind))))
                rows.append(dict(kind=kind, thr=thr, period="HOLD", **summ(bets(hold, thr, kind))))
        md += ["Betting when model edge >= thr (taker = buy at ask; maker_NO = resting NO bid at 1-ask, fill assumed):",
               pd.DataFrame(rows).round(3).to_markdown(index=False), ""]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/stocks_model.md").write_text("\n".join(md))
    json.dump(params, open(ROOT / "data/stocks_params.json", "w"))
    print("\n".join(md))


def live():
    box = pd.read_parquet(ROOT / "data/box.parquet")
    params = json.load(open(ROOT / "data/stocks_params.json"))
    b = features(box)
    last = b.sort_values("date").groupby("player").tail(1).copy()
    # projection for the NEXT game: include the last game in the cumulative stats
    for c in ("min", "stl", "blk"):
        last[f"cum_{c}"] = last[f"cum_{c}"] + last[c].fillna(0)
    last["cum_games"] = last.cum_games + last.played
    pm = b[b.played].sort_values("date").groupby("player")["min"]
    last["proj_min"] = 0.6 * last.player.map(pm.apply(lambda x: x.ewm(span=5).mean().iloc[-1])) + \
        0.4 * last.cum_min / last.cum_games.replace(0, np.nan)
    last["key"] = last.player.map(norm)
    tf = team_factors(b)
    now = pd.Timestamp.now(tz="UTC")
    rows = []
    for series, stat in STAT.items():
        K, R = params[stat]
        lr = league_rate(b, stat, now)
        ms, cur = [], ""
        for _ in range(5):
            for a in range(6):
                try:
                    d = json.load(urllib.request.urlopen(f"{API}/markets?series_ticker={series}&status=open&limit=1000"
                                                         + (f"&cursor={cur}" if cur else ""), timeout=30)); break
                except Exception:
                    time.sleep(3)
            ms += d.get("markets", []); cur = d.get("cursor")
            if not cur or not d.get("markets"):
                break
        for m in ms:
            sub = m.get("yes_sub_title") or ""
            if ":" not in sub:
                continue
            pl, k = sub.split(":")[0], int(re.search(r"(\d+)\+", sub).group(1))
            x = last[last.key == norm(pl)]
            if x.empty:
                continue
            xr = x.iloc[0].copy()
            code = m["event_ticker"].split("-")[1][7:]
            teams = next(([K2E.get(code[:i], code[:i]), K2E.get(code[i:], code[i:])] for i in (2, 3, 4)
                          if {K2E.get(code[:i], code[:i]), K2E.get(code[i:], code[i:])} >= {xr.team}), None)
            if teams is None:
                continue
            opp = [tm for tm in teams if tm != xr.team][0]
            xr[f"fac_{stat}"] = tf[stat].get(opp, 1.0)
            p = model_p(xr, stat, k, K, R, lr)
            a, bd = float(m.get("yes_ask_dollars") or 0), float(m.get("yes_bid_dollars") or 0)
            if not (0 < bd < a < 1) or p != p:
                continue
            ey = p - (a + float(probs.kalshi_fee(a)))
            en = (1 - p) - ((1 - bd) + float(probs.kalshi_fee(1 - bd)))
            mk = (1 - p) - ((1 - a) + 0.0175 * a * (1 - a))
            rows.append(dict(stat=stat, market=sub, game=m["event_ticker"].split("-")[1], model=round(p, 3), bid=bd, ask=a,
                             proj_min=round(float(x.iloc[0].proj_min), 1), edge_yes=round(ey, 3), edge_no=round(en, 3),
                             maker_no_edge=round(mk, 3)))
    d = pd.DataFrame(rows)
    (ROOT / "paper").mkdir(exist_ok=True)
    d.to_csv(ROOT / "paper/stocks_board.csv", index=False)
    pd.set_option("display.width", 200)
    d["best"] = d[["edge_yes", "edge_no"]].max(axis=1)
    print(d.sort_values("best", ascending=False).head(25).to_string(index=False))
    print("\nmaker NO (rest a NO bid at 1-ask):")
    print(d.sort_values("maker_no_edge", ascending=False).head(15).to_string(index=False))


if __name__ == "__main__":
    {"backtest": backtest, "live": live}[sys.argv[1]]()
