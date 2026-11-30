"""Women's CBB: efficiency model vs Kalshi's own moneyline prices (no sportsbook involved).

Kalshi price = leak-safe pre-tip candle (kalshi_hist.py; >= 3h before close), tradeable quotes only.
Model = adjusted-efficiency ratings using only games before game day; P(win) = Phi(margin / 11.5)
(11.5 minimised log-loss on 2024-26 games).
Tests (DEV = games before Nov 16, HOLD = after, scored once):
  1. accuracy: log-loss of Kalshi mid vs model
  2. does the model add information? logistic fit of outcome on [logit(Kalshi mid), logit(model)] on DEV
  3. betting: buy YES/NO at the ask when model - (price + fee) >= thr
  4. Kalshi price-band check (favourite-longshot) for women's CBB
Writes reports/kalshi_direct.md.
"""
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import norm
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from kalshi_hist import get  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
SIGMA = 11.5


def nn(s):
    s = str(s).lower().replace("st.", "st").replace("state", "st").replace("&", "and")
    return re.sub(r"[^a-z]", "", s)


def event_teams():
    cache = ROOT / "data/event_teams.json"
    if cache.exists():
        return json.loads(cache.read_text())
    out, cur = {}, ""
    for _ in range(10):
        d = get(f"{API}/markets?series_ticker=KXNCAAWBGAME&status=settled&limit=1000" + (f"&cursor={cur}" if cur else ""))
        for m in d.get("markets", []):
            out.setdefault(m["event_ticker"], []).append(m.get("yes_sub_title"))
        cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
        time.sleep(0.6)
    cache.write_text(json.dumps(out))
    return out


def build():
    k = pd.read_parquet(ROOT / "data/kalshi_game.parquet")
    k = k[(k.yes_bid > 0.01) & (k.yes_ask < 0.99) & ((k.yes_ask - k.yes_bid) <= 0.05)].copy()
    ev = event_teams()
    k["opp"] = [next((t for t in ev.get(e, []) if t != me), None) for e, me in zip(k.event, k.yes_sub)]
    p = pd.read_parquet(ROOT / "data/preds.parquet"); p = p[p.season == p.season.max()].copy()
    p["day"] = p.date.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.date
    names = sorted(set(p.home) | set(p.away))
    m = lambda kn: (sorted([n for n in names if nn(n).startswith(nn(kn))], key=len) or [None])[0]
    k["t"], k["o"] = k.yes_sub.map(m), k.opp.map(m)
    k["day"] = pd.to_datetime(k.occurrence, format="ISO8601", utc=True).dt.tz_convert("America/New_York").dt.date
    rows = []
    for r in k.itertuples():
        if r.t is None or r.o is None:
            continue
        g = p[((p.home == r.t) & (p.away == r.o)) | ((p.home == r.o) & (p.away == r.t))]
        g = g[[abs((d - r.day).days) <= 1 for d in g.day]]
        if g.empty:
            continue
        g = g.iloc[0]
        mu = g.pred_margin if g.home == r.t else -g.pred_margin
        rows.append(dict(date=pd.Timestamp(g.date, tz="UTC"), model=norm.cdf(mu / SIGMA), yes_ask=r.yes_ask, yes_bid=r.yes_bid,
                         won=float(r.result == "yes"), n_prior=g.n_prior_games))
    x = pd.DataFrame(rows); x["mid"] = (x.yes_ask + x.yes_bid) / 2
    return x, len(k)


def trades(z, col, thr):
    o = []
    for r in z.itertuples():
        pm = getattr(r, col)
        for price, pp, w in ((r.yes_ask, pm, r.won), (1 - r.yes_bid, 1 - pm, 1 - r.won)):
            if not 0.05 <= price <= 0.95:
                continue
            c = price + float(probs.kalshi_fee(price))
            if pp - c >= thr:
                o.append(dict(price=price, cost=c, edge=pp - c, won=w, pnl=w - c))
    return pd.DataFrame(o)


def summ(t):
    if t.empty:
        return dict(bets=0)
    r = t.pnl / t.cost
    roi = t.pnl.sum() / t.cost.sum()
    return dict(bets=len(t), win_pct=t.won.mean(), avg_price=t.price.mean(), avg_edge=t.edge.mean(), roi=roi,
                roi_ci95=1.96 * r.std(ddof=1) / np.sqrt(len(t)), p=stats.ttest_1samp(r, 0).pvalue / 2 if roi > 0 else 1.0)


def main():
    x, nk = build()
    lg = lambda q: np.log(np.clip(q, .01, .99) / (1 - np.clip(q, .01, .99)))
    ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
    split = pd.Timestamp("2026-11-16", tz="UTC")
    dev, hold = x[x.date < split].copy(), x[x.date >= split].copy()
    lr = LogisticRegression(C=1.0).fit(np.column_stack([lg(dev.mid), lg(dev.model)]), dev.won)
    for z in (dev, hold):
        z["blend"] = lr.predict_proba(np.column_stack([lg(z.mid), lg(z.model)]))[:, 1]
    md = ["# Women's CBB: model vs Kalshi moneylines", "",
          f"Kalshi games with a tradeable pre-tip quote: {nk:,}; matched to model: {len(x):,} "
          f"(DEV {len(dev):,}, HOLD {len(hold):,}).", "",
          "## 1. Accuracy (log-loss, lower = better)",
          pd.DataFrame([dict(period=n, kalshi=ll(z.mid, z.won), model=ll(z.model, z.won), blend=ll(z.blend, z.won))
                        for n, z in (("DEV", dev), ("HOLD", hold))]).round(4).to_markdown(index=False), "",
          f"## 2. Does the model add information beyond Kalshi?  Blend weights [logit(Kalshi), logit(model)] = "
          f"{np.round(lr.coef_[0], 3).tolist()} (fit on DEV). Model weight > 0 with lower HOLD log-loss for the "
          "blend = real extra information.", ""]
    for col in ("model", "blend"):
        g = pd.DataFrame([dict(thr=t, **summ(trades(dev, col, t))) for t in (0.02, 0.05, 0.08, 0.12)])
        md += [f"## 3. Betting `{col}` — DEV", g.round(4).to_markdown(index=False), ""]
        ok = g[g.bets >= 50]
        if len(ok):
            thr = float(ok.sort_values("roi", ascending=False).thr.iloc[0])
            md += [f"### HOLD (scored once), thr {thr:.0%}", pd.DataFrame([summ(trades(hold, col, thr))]).round(4).to_markdown(index=False), ""]
    rows = []
    for r in x.itertuples():
        for price, w in ((r.yes_ask, r.won), (1 - r.yes_bid, 1 - r.won)):
            c = price + float(probs.kalshi_fee(price)); rows.append(dict(price=price, cost=c, won=w, pnl=w - c))
    b = pd.DataFrame(rows); b["band"] = pd.cut(b.price, [0, .1, .2, .35, .5, .65, .8, .9, 1])
    md += ["## 4. Buy every Kalshi price band at the ask (after fee)",
           b.groupby("band", observed=True).apply(lambda z: pd.Series({"n": len(z), "avg_price": z.price.mean(),
               "win_rate": z.won.mean(), "roi": z.pnl.sum() / z.cost.sum()}), include_groups=False).round(3).to_markdown(), ""]
    (ROOT / "reports/kalshi_direct.md").write_text("\n".join(md))
    x.to_parquet(ROOT / "data/kalshi_model_rows.parquet")
    print("\n".join(md))


if __name__ == "__main__":
    main()
