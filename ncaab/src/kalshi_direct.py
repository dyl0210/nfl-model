"""Two direct tests against Kalshi's own CBB moneyline prices (no sportsbook in the loop):
  1. Favourite-longshot pattern: ROI of buying each Kalshi price band at the pre-tip ask, after fee.
  2. The efficiency-ratings model vs Kalshi: accuracy and ROI of betting model edges at Kalshi prices.
Writes reports/kalshi_direct.md.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from kalshi_vs_sharp import event_teams, nn, summ  # noqa: E402


def quotes():
    k = pd.read_parquet(ROOT / "data/kalshi_game.parquet")
    k = k[(k.yes_bid > 0.01) & (k.yes_ask < 0.99) & ((k.yes_ask - k.yes_bid) <= 0.05)].copy()
    k["won"] = (k.result == "yes").astype(float)
    return k


def bands(k):
    rows = []
    for r in k.itertuples():
        for price, w in ((r.yes_ask, r.won), (1 - r.yes_bid, 1 - r.won)):
            c = price + float(probs.kalshi_fee(price))
            rows.append(dict(price=price, cost=c, won=w, pnl=(1 - c) if w else -c))
    x = pd.DataFrame(rows); x["band"] = pd.cut(x.price, [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1])
    return x.groupby("band", observed=True).apply(lambda z: pd.Series({
        "n": len(z), "avg_price": z.price.mean(), "win_rate": z.won.mean(), "roi_after_fee": z.pnl.sum() / z.cost.sum(),
        "z_win_vs_price": (z.won.mean() - z.price.mean()) / np.sqrt(z.price.mean() * (1 - z.price.mean()) / len(z))}),
        include_groups=False)


def model_vs_kalshi(k):
    ev = event_teams()
    k = k.copy()
    k["opp"] = [next((t for t in ev.get(e, []) if t != me), None) for e, me in zip(k.event, k.yes_sub)]
    p = pd.read_parquet(ROOT / "data/preds.parquet"); p = p[p.season == p.season.max()].copy()
    names = sorted(set(p.home) | set(p.away))
    m = lambda kn: (sorted([n for n in names if nn(n).startswith(nn(kn))], key=len) or [None])[0]
    k["t"], k["o"] = k.yes_sub.map(m), k.opp.map(m)
    k["day"] = pd.to_datetime(k.occurrence, format="ISO8601", utc=True).dt.tz_convert("America/New_York").dt.date
    p["day"] = p.date.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.date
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
        rows.append(dict(model_p=norm.cdf(mu / 11.3), yes_ask=r.yes_ask, yes_bid=r.yes_bid, won=r.won))
    return pd.DataFrame(rows)


def trades(z, thr):
    o = []
    for r in z.itertuples():
        for price, pp, w in ((r.yes_ask, r.model_p, r.won), (1 - r.yes_bid, 1 - r.model_p, 1 - r.won)):
            if not 0.05 <= price <= 0.95:
                continue
            c = price + float(probs.kalshi_fee(price))
            if pp - c >= thr:
                o.append(dict(price=price, cost=c, edge=pp - c, won=w, pnl=(1 - c) if w else -c))
    return pd.DataFrame(o)


def main():
    k = quotes()
    md = ["# Direct tests against Kalshi CBB moneylines", "", f"{len(k):,} games with a tradeable pre-tip quote.", "",
          "## 1. Buy every Kalshi price band at the ask (after fee)",
          "`z_win_vs_price` = how many standard errors the win rate is from the price (|z| < 2 = noise).",
          bands(k).round(3).to_markdown(), ""]
    x = model_vs_kalshi(k)
    y = x.won
    ll = lambda q: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
    x["mid"] = (x.yes_ask + x.yes_bid) / 2
    md += ["## 2. Efficiency model vs Kalshi", f"{len(x):,} games. Log-loss: Kalshi mid {ll(x.mid):.4f}, model {ll(x.model_p):.4f}.", "",
           pd.DataFrame([dict(thr=t, **summ(trades(x, t))) for t in (0.02, 0.05, 0.10, 0.15)]).round(4).to_markdown(index=False), ""]
    (ROOT / "reports/kalshi_direct.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
