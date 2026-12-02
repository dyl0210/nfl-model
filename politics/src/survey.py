"""Politics / mentions markets on Kalshi: are prices calibrated, and does buying YES or NO pay after fees?

  python3 politics/src/survey.py list      -> politics/data/markets.parquet   (settled markets, mention + Trump series)
  python3 politics/src/survey.py quotes    -> politics/data/quotes.parquet    (tradable pre-event snapshot per market)
  python3 politics/src/survey.py analyze   -> politics/reports/survey.md

Snapshots (all are real prices available at that time -- the test is "could you have bet this?"):
  mention markets ("what will X say"): words get said once the event starts, so the event start is estimated as the
     first hour any market in the event jumps to >= 0.90 after being < 0.70; quote = last candle >= 2h before that
     (or close - 2h if nothing jumped). Markets already >= 0.90 or <= 0.02 at the snapshot are dropped.
  count / schedule markets (posts, golf, endorsements, nominations ...): quote at 25% of the market's life
     (early-week forecast, before most of the count is known).
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "eda/src")); sys.path.insert(0, str(ROOT.parent / "src"))
from fetch import API, get, settled, ts  # noqa: E402

COUNT = ["KXTRUTHSOCIAL", "KXTRUTHSOCIALD", "KXTRUMPGOLFD", "KXDCGOLFVISITCOUNT", "KXTRUMPDCGOLFDAYS", "KXTRUMPENDORSEMENTS",
         "KXTRUMPNOMNUM", "KXPARDONSTRUMP", "KXTRUMPDELETE", "KXTRUMPPHOTOD", "KXTRUMPACTD", "KXTRUMPEOD", "KXPOTUSTWEETS",
         "KXELONTWEETS", "KXTRUMPNUMSTATES", "KXTRUMPVISITWEEK", "KXBILLSSIGNED", "KXBILLSCOUNTWEEKLY", "KXTRUMPMEETM",
         "KXTRUMPSTATESMON", "KXTRUMPGAGGLED", "KXTRUMPINTERVIEWD", "KXTRUMPPHOTO", "KXFEDTWEETS"]


def do_list():
    ser = get(f"{API}/series?limit=20000").get("series", [])
    names = sorted({x["ticker"] for x in ser if x.get("category") == "Mentions" or "MENTION" in x["ticker"]} | set(COUNT))
    rows = []
    for i, s in enumerate(names):
        for m in settled(s):
            rows.append(dict(series=s, kind="count" if s in COUNT else "mention", event=m["event_ticker"], ticker=m["ticker"],
                             sub=m.get("yes_sub_title"), result=m.get("result"), volume=float(m.get("volume_fp") or 0),
                             open=ts(m["open_time"]), close=ts(m["close_time"]), title=m.get("title")))
        if i % 25 == 0:
            print(i, len(names), s, len(rows), flush=True)
    d = pd.DataFrame(rows)
    d = d[d.result.isin(["yes", "no"])]
    d.to_parquet(ROOT / "data/markets.parquet")
    print(d.groupby(["kind", "series"]).agg(events=("event", "nunique"), mkts=("ticker", "size"), vol=("volume", "sum"))
          .sort_values("vol", ascending=False).head(40).to_string())


def candles(series, ev, a, b):
    f = ROOT / "data/raw" / f"{ev}.json"
    if f.exists():
        return json.loads(f.read_text())
    out = {"market_tickers": [], "market_candlesticks": []}
    per = 60 if b - a <= 40 * 86400 else 1440
    c = get(f"{API}/series/{series}/events/{ev}/candlesticks?start_ts={a}&end_ts={b}&period_interval={per}")
    if c:
        out = c
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(out)); time.sleep(0.12)
    return out


def px(x, k):
    v = x.get(k, {}).get("close_dollars")
    return float(v) if v else np.nan


def do_quotes():
    d = pd.read_parquet(ROOT / "data/markets.parquet")
    d = d[d.volume >= 200]
    rows = []
    evs = list(d.groupby("event"))
    for i, (ev, mm) in enumerate(evs):
        s, kind = mm.series.iloc[0], mm.kind.iloc[0]
        a, b = int(mm.open.min()), int(mm.close.max())
        c = candles(s, ev, a, b)
        series = {tk: cs for tk, cs in zip(c.get("market_tickers", []), c.get("market_candlesticks", []))}
        if kind == "mention":
            start = b
            for cs in series.values():
                seen_low = False
                for x in cs:
                    p = px(x, "price") if not np.isnan(px(x, "price")) else px(x, "yes_bid")
                    if p == p and p < 0.70:
                        seen_low = True
                    if seen_low and p == p and p >= 0.90:
                        start = min(start, x["end_period_ts"]); break
            cut = start - 2 * 3600
        else:
            cut = a + int(0.25 * (b - a))
        for m in mm.itertuples():
            cs = [x for x in series.get(m.ticker, []) if x["end_period_ts"] <= cut]
            if not cs:
                continue
            x = cs[-1]; bid, ask = px(x, "yes_bid"), px(x, "yes_ask")
            if not (bid == bid and ask == ask) or ask - bid > 0.10:
                continue
            rows.append(dict(series=s, kind=kind, event=ev, ticker=m.ticker, sub=m.sub, bid=bid, ask=ask, mid=(bid + ask) / 2,
                             won=int(m.result == "yes"), cut=cut, close=b, volume=m.volume))
        if i % 200 == 0:
            print(i, len(evs), len(rows), flush=True)
    q = pd.DataFrame(rows)
    q.to_parquet(ROOT / "data/quotes.parquet"); print("saved", len(q))


def fee(p):
    return np.ceil(0.07 * p * (1 - p) * 100) / 100


def roi(z, side):
    """Buy YES at ask (side=yes) or NO at 1-bid, taker fee; event-clustered bootstrap CI."""
    c = (z.ask if side == "yes" else 1 - z.bid); c = c + fee(c)
    w = z.won if side == "yes" else 1 - z.won
    t = pd.DataFrame(dict(event=z.event, cost=c, pnl=w - c))
    if len(t) < 20:
        return dict(n=len(t))
    g = t.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
    idx = np.random.default_rng(0).integers(0, len(g), (1000, len(g)))
    bs = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
    return dict(n=len(t), events=len(g), roi=t.pnl.sum() / t.cost.sum(), lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5))


def do_analyze():
    q = pd.read_parquet(ROOT / "data/quotes.parquet")
    q = q[(q.mid > 0.02) & (q.mid < 0.98)]
    q["bin"] = pd.cut(q.mid, [0, .1, .2, .35, .5, .65, .8, .9, 1])
    md = ["# Politics / mentions markets: calibration and naive strategies (taker fees)", "",
          f"{len(q)} markets, {q.event.nunique()} events, {q.series.nunique()} series. Snapshot rules in politics/src/survey.py.", ""]
    for kind, z in q.groupby("kind"):
        md += [f"## {kind} markets: {len(z)} markets / {z.event.nunique()} events", "",
               "### Calibration (price bucket -> actual YES rate)", "",
               z.groupby("bin", observed=True).agg(n=("won", "size"), price=("mid", "mean"), actual=("won", "mean")).round(3).to_markdown(), ""]
        z = z.sort_values("cut"); half = z.cut.median()
        rr = []
        for nm, lo, hi in (("YES < 20c", 0, .2), ("YES 20-50c", .2, .5), ("YES 50-80c", .5, .8), ("YES > 80c", .8, 1)):
            zz = z[(z.mid >= lo) & (z.mid < hi)]
            for side in ("yes", "no"):
                for per, w in (("1st half", zz[zz.cut < half]), ("2nd half", zz[zz.cut >= half]), ("all", zz)):
                    rr.append(dict(bucket=nm, buy=side, period=per, **roi(w, side)))
        md += ["### Buy every market in the bucket", "", pd.DataFrame(rr).round(3).to_markdown(index=False), ""]
        top = z.groupby("series").agg(events=("event", "nunique"), n=("won", "size"), price=("mid", "mean"), actual=("won", "mean"))
        top = top[top.n >= 30].sort_values("n", ascending=False).head(25)
        top["gap"] = top.actual - top.price
        md += ["### By series (>= 30 markets)", "", top.round(3).to_markdown(), ""]
    (ROOT / "reports/survey.md").write_text("\n".join(md)); print("\n".join(md))


if __name__ == "__main__":
    {"list": do_list, "quotes": do_quotes, "analyze": do_analyze}[sys.argv[1]]()
