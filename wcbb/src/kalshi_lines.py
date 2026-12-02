"""Women's CBB: efficiency model vs Kalshi SPREAD (KXNCAAWBSPREAD) and TOTAL (KXNCAAWBTOTAL) ladders.

Quotes: eda/src/fetch.py leak-safe pre-game candle (close - 3h). Model: pred_margin / pred_total from ratings.py
(games before game day only). P(team wins by > k) = Phi((mu - k) / SIG_M); P(total > k) = Phi((mu_t - k) / SIG_T),
SIG_T estimated from past seasons' residuals. Split DEV (< Nov 16) / HOLD.
  python3 wcbb/src/kalshi_lines.py   -> wcbb/reports/kalshi_lines.md
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(ROOT.parent / "src"))
from kalshi_direct import nn  # noqa: E402
import probs  # noqa: E402

SIG_M = 11.5


def main():
    ev = json.loads((ROOT / "data/event_teams.json").read_text())
    p = pd.read_parquet(ROOT / "data/preds.parquet")
    past = p[(p.season < p.season.max()) & p.home_score.notna()]
    sig_t = float(np.std((past.home_score + past.away_score) - past.pred_total))
    p = p[p.season == p.season.max()].copy()
    p["day"] = p.date.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.date
    names = sorted(set(p.home) | set(p.away))
    mname = lambda kn: (sorted([n for n in names if nn(n).startswith(nn(kn))], key=len) or [None])[0]
    rows = []
    for series, kind in (("KXNCAAWBSPREAD", "spread"), ("KXNCAAWBTOTAL", "total")):
        k = pd.read_parquet(ROOT.parent / f"eda/data/{series}.parquet")
        k = k[(k.bid > 0) & (k.ask < 1) & (k.ask - k.bid <= 0.08)]
        for r in k.itertuples():
            code = r.event.split("-", 1)[1]
            teams = ev.get(f"KXNCAAWBGAME-{code}")
            if not teams or len(teams) != 2:
                continue
            t1, t2 = mname(teams[0]), mname(teams[1])
            if not t1 or not t2:
                continue
            day = pd.to_datetime(code[:7], format="%y%b%d").date()
            g = p[(((p.home == t1) & (p.away == t2)) | ((p.home == t2) & (p.away == t1)))]
            g = g[[abs((d - day).days) <= 1 for d in g.day]]
            if g.empty or pd.isna(r.floor):
                continue
            g = g.iloc[0]
            if kind == "total":
                prob = norm.sf((r.floor - g.pred_total) / sig_t)
            else:
                who = teams[0] if nn(r.sub).startswith(nn(teams[0])) else teams[1] if nn(r.sub).startswith(nn(teams[1])) else None
                if who is None:
                    continue
                me = mname(who)
                mu = g.pred_margin if g.home == me else -g.pred_margin
                prob = norm.sf((r.floor - mu) / SIG_M)
            rows.append(dict(kind=kind, event=r.event, date=pd.Timestamp(day), floor=r.floor, model=float(prob),
                             bid=r.bid, ask=r.ask, won=int(r.result == "yes")))
    x = pd.DataFrame(rows)
    ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
    split = pd.Timestamp("2026-11-16")
    md = [f"# Women's CBB spreads & totals: model vs Kalshi (total SD {sig_t:.1f}, margin SD {SIG_M})", ""]
    acc, bets = [], []
    for (kind, per), z in x.assign(per=np.where(x.date < split, "DEV", "HOLD")).groupby(["kind", "per"]):
        acc.append(dict(kind=kind, period=per, markets=len(z), games=z.event.nunique(),
                        ll_kalshi=ll((z.bid + z.ask) / 2, z.won), ll_model=ll(z.model, z.won)))
        for thr in (0.03, 0.06, 0.10):
            t = []
            for r in z.itertuples():
                for price, q, w in ((r.ask, r.model, r.won), (1 - r.bid, 1 - r.model, 1 - r.won)):
                    c = price + float(probs.kalshi_fee(price))
                    if q - c >= thr and 0.05 <= price <= 0.95:
                        t.append(dict(event=r.event, cost=c, pnl=w - c))
            t = pd.DataFrame(t)
            if len(t) < 10:
                continue
            gg = t.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
            idx = np.random.default_rng(0).integers(0, len(gg), (1000, len(gg)))
            bs = gg.p.values[idx].sum(1) / gg.c.values[idx].sum(1)
            bets.append(dict(kind=kind, period=per, thr=thr, bets=len(t), games=len(gg), roi=t.pnl.sum() / t.cost.sum(),
                             lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5)))
    md += ["## Log-loss (lower = better)", "", pd.DataFrame(acc).round(4).to_markdown(index=False), "",
           "## Taker bets at model edge >= thr (event-clustered CI)", "", pd.DataFrame(bets).round(3).to_markdown(index=False)]
    (ROOT / "reports/kalshi_lines.md").write_text("\n".join(md)); print("\n".join(md))


if __name__ == "__main__":
    main()
