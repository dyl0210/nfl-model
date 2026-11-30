"""Backtest: buy Kalshi men's CBB moneylines when cheaper than the Pinnacle/Circa fair price.

Kalshi price: leak-safe pre-game candle (kalshi_hist.py). Sharp fair: latest Pinnacle/Circa no-vig
snapshot taken AT OR BEFORE the Kalshi candle (no look-ahead), within 14 hours of it.
Only tradeable quotes (bid > 1c, ask < 99c, spread <= 5c). Kalshi taker fee included.
Split by date: Nov 1-15 = DEV (choose threshold), Nov 16+ = HOLD (score once).
Writes reports/kalshi_vs_sharp.md.
"""
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src"))
import probs  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"


def nn(s):
    s = str(s).lower().replace("st.", "st").replace("state", "st").replace("&", "and")
    s = re.sub(r"\(.*?\)", lambda m: m.group(0).replace("(", "").replace(")", ""), s)
    return re.sub(r"[^a-z]", "", s)


def event_teams():
    """event_ticker -> list of the two Kalshi team names (yes_sub_title of both markets). Cached."""
    cache = ROOT / "data/event_teams.json"
    if cache.exists():
        return json.loads(cache.read_text())
    from kalshi_hist import get
    out, cur = {}, ""
    for _ in range(10):
        d = get(f"{API}/markets?series_ticker=KXNCAAMBGAME&status=settled&limit=1000" + (f"&cursor={cur}" if cur else ""))
        for m in d.get("markets", []):
            out.setdefault(m["event_ticker"], []).append(m.get("yes_sub_title"))
        cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
        time.sleep(0.6)
    cache.write_text(json.dumps(out))
    return out


def match_team(k, names):
    """Kalshi short name -> Odds API full name whose start matches (e.g. 'Norfolk St.' -> 'Norfolk St Spartans')."""
    kk = nn(k)
    c = [n for n in names if nn(n).startswith(kk)]
    if len(c) > 1:  # prefer the shortest extra suffix (mascot only)
        c = sorted(c, key=lambda n: len(nn(n)))
    return c[0] if c else None


def join():
    k = pd.read_parquet(ROOT / "data/kalshi_game.parquet")
    sh = pd.read_parquet(ROOT / "data/sharp_lines.parquet")
    sh = sh[sh.market == "h2h"].copy()
    sh["snapshot"] = pd.to_datetime(sh.snapshot, utc=True)
    sh["commence"] = pd.to_datetime(sh.commence, utc=True)
    ev = event_teams()
    k["teams"] = k.event.map(ev)
    k["team"] = k.yes_sub
    k["opp"] = [next((t for t in (ts or []) if t != me), None) for ts, me in zip(k.teams, k.team)]
    rows = []
    games = sh.groupby(["home", "away", "commence"])
    names = sorted(set(sh.home) | set(sh.away))
    # index sharp rows by (team full name, game day)
    sh["gday"] = sh.commence.dt.tz_convert("America/New_York").dt.date
    for r in k.itertuples():
        if not r.opp:
            continue
        t, o = match_team(r.team, names), match_team(r.opp, names)
        if not t or not o:
            continue
        ce = pd.Timestamp(r.candle_end)
        cand = sh[(sh.name == t) & (((sh.home == t) & (sh.away == o)) | ((sh.home == o) & (sh.away == t)))
                  & (sh.snapshot <= ce) & (sh.snapshot >= ce - pd.Timedelta(hours=14))
                  & (sh.commence >= ce) & (sh.commence <= ce + pd.Timedelta(hours=40))]
        if cand.empty:
            continue
        last = cand[cand.snapshot == cand.snapshot.max()]
        rows.append(dict(event=r.event, team=t, opp=o, candle_end=ce, snapshot=last.snapshot.iloc[0],
                         commence=last.commence.iloc[0], fair=last.fair.mean(), n_sharps=last.book.nunique(),
                         books="+".join(sorted(last.book.unique())), yes_ask=r.yes_ask, yes_bid=r.yes_bid,
                         won=float(r.result == "yes")))
    return pd.DataFrame(rows), len(k)


def trades(x, thr):
    out = []
    for r in x.itertuples():
        for side, price, p, win in (("YES", r.yes_ask, r.fair, r.won == 1), ("NO", 1 - r.yes_bid, 1 - r.fair, r.won == 0)):
            if not 0.02 <= price <= 0.98:
                continue
            cost = price + float(probs.kalshi_fee(price))
            if p - cost >= thr:
                out.append(dict(date=r.commence, side=side, price=price, cost=cost, fair=p, edge=p - cost,
                                won=win, pnl=(1 - cost) if win else -cost))
    return pd.DataFrame(out)


def summ(t):
    if t.empty:
        return dict(bets=0)
    r = t.pnl / t.cost
    roi = t.pnl.sum() / t.cost.sum()
    return dict(bets=len(t), win_pct=t.won.mean(), avg_price=t.price.mean(), avg_edge=t.edge.mean(), roi=roi,
                roi_ci95=1.96 * r.std(ddof=1) / np.sqrt(len(t)), p=stats.ttest_1samp(r, 0).pvalue / 2 if roi > 0 else 1.0)


def main():
    x, nk = join()
    md = ["# Kalshi men's CBB moneylines vs Pinnacle/Circa — backtest", "",
          f"Kalshi games with a pre-game price: {nk:,}; matched to a sharp snapshot taken before the Kalshi "
          f"price: {len(x):,} ({x.books.value_counts().to_dict()}).", ""]
    n0 = len(x)
    x = x[(x.yes_bid > 0.01) & (x.yes_ask < 0.99) & ((x.yes_ask - x.yes_bid) <= 0.05)].copy()
    x["mid"] = (x.yes_ask + x.yes_bid) / 2
    md += [f"Tradeable quotes (spread <= 5c): {len(x):,} of {n0:,}. Mean |Kalshi mid − sharp fair| = "
           f"{(x.mid - x.fair).abs().mean():.3f}; mean minutes between sharp snapshot and Kalshi price = "
           f"{((x.candle_end - x.snapshot).dt.total_seconds() / 60).mean():.0f}.", ""]
    y = x.won
    ll = lambda p: float(-np.mean(y * np.log(np.clip(p, .01, .99)) + (1 - y) * np.log(1 - np.clip(p, .01, .99))))
    md += ["## Accuracy before tip", pd.DataFrame([dict(source="Kalshi mid", logloss=ll(x.mid)),
                                                    dict(source="Pinnacle/Circa fair", logloss=ll(x.fair))]).round(4).to_markdown(index=False), ""]
    split = pd.Timestamp("2026-11-16", tz="UTC")
    dev, hold = x[x.commence < split], x[x.commence >= split]
    g = pd.DataFrame([dict(thr=t, **summ(trades(dev, t))) for t in (0.0, 0.01, 0.02, 0.03, 0.05)])
    md += [f"## DEV (Nov 1-15, {len(dev):,} games): buy when Kalshi is ≥ thr cheaper than sharp fair, after fee",
           g.round(4).to_markdown(index=False), ""]
    ok = g[g.bets >= 50]
    if len(ok):
        thr = float(ok.sort_values("roi", ascending=False).thr.iloc[0])
        h = trades(hold, thr)
        md += [f"## HOLD (Nov 16+, {len(hold):,} games), scored once at thr {thr:.0%}", pd.DataFrame([summ(h)]).round(4).to_markdown(index=False), ""]
        if len(h):
            md += [pd.DataFrame({k: summ(v) for k, v in h.groupby("side")}).T.round(4).to_markdown(), ""]
    allt = trades(x, 0.0)
    if len(allt):
        allt["band"] = pd.cut(allt.price, [0, .2, .4, .6, .8, 1])
        md += ["## All +EV Kalshi prices (thr 0) by price band, whole period",
               allt.groupby("band", observed=True).apply(lambda t: pd.Series(summ(t)), include_groups=False).round(4).to_markdown(), ""]
    (ROOT / "reports/kalshi_vs_sharp.md").write_text("\n".join(md))
    x.to_parquet(ROOT / "data/kalshi_vs_sharp_rows.parquet")
    print("\n".join(md))


if __name__ == "__main__":
    main()
