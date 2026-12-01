"""Whole-exchange survey: which Kalshi categories / series are mispriced?

Step 1  list every market settled in the last ~75 days (paginated /markets?status=settled, no series filter)
Step 2  attach category from /series; keep markets open >= 48h with volume >= MIN_VOL
Step 3  per category, take the top series by volume and sample up to N_EVENTS events each
Step 4  one event-level hourly candlestick call per event; quote = last candle ending <= close - 24h
        (24 hours before the market stopped trading: no same-day information)
Writes eda/data/survey_markets.parquet (step 1-2) and eda/data/survey_quotes.parquet (step 4).
  python3 eda/src/survey.py list
  python3 eda/src/survey.py quotes
  python3 eda/src/survey.py analyze   -> eda/reports/survey.md
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src"))
import probs  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
RAW = ROOT / "data/raw/survey"
MIN_VOL, TOP_SERIES, N_EVENTS, HOURS = 500, 12, 60, 24
MAX_PAGES = 2500          # Kalshi settles millions of tiny markets; ~2.5M most-recent is plenty
DONE = ("KXNBA", "KXNCAAMB", "KXNCAAWB", "KXNHL", "KXHIGH", "KXLOWT")   # already studied in detail


def get(url):
    for a in range(8):
        try:
            return json.load(urllib.request.urlopen(url, timeout=60))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(1.5 * (a + 1)); continue
            if e.code in (400, 404):
                return {}
            time.sleep(2)
        except Exception:
            time.sleep(3)
    return {}


def ts(s):
    return pd.Timestamp(s).timestamp()


def list_markets():
    cats = {s["ticker"]: (s.get("category") or "?", s.get("title")) for s in get(f"{API}/series?limit=50000").get("series", [])}
    rows, cur, n = [], "", 0
    min_close = int(time.time() - 75 * 86400)
    while True:
        d = get(f"{API}/markets?status=settled&limit=1000&min_close_ts={min_close}" + (f"&cursor={cur}" if cur else ""))
        for m in d.get("markets", []):
            vol = float(m.get("volume_fp") or 0)
            if vol < MIN_VOL or m.get("result") not in ("yes", "no"):
                continue
            ser = m["event_ticker"].split("-")[0]
            rows.append(dict(ticker=m["ticker"], event=m["event_ticker"], series=ser, category=cats.get(ser, ("?", ""))[0],
                             series_title=cats.get(ser, ("?", ""))[1], title=m.get("title"), sub=m.get("yes_sub_title"),
                             open_time=m.get("open_time"), close_time=m["close_time"], result=m["result"], volume=vol))
        cur = d.get("cursor"); n += 1
        if n % 25 == 0:
            print(n, "pages", len(rows), "kept", flush=True)
        if not cur or not d.get("markets") or n >= MAX_PAGES:
            break
        time.sleep(0.15)
    df = pd.DataFrame(rows)
    df["dur_h"] = (pd.to_datetime(df.close_time, utc=True, format="ISO8601") - pd.to_datetime(df.open_time, utc=True, format="ISO8601")).dt.total_seconds() / 3600
    df.to_parquet(ROOT / "data/survey_markets.parquet")
    print("saved", len(df), "markets;", df.category.value_counts().to_dict())


def list_recurring():
    """Per-series listing for recurring non-sports series (daily/weekly/monthly/quarterly): far more efficient than paging
    every settled market on the exchange (millions of tiny Exotics)."""
    ss = get(f"{API}/series?limit=50000").get("series", [])
    pick = [s for s in ss if s.get("frequency") in ("daily", "weekly", "monthly", "quarterly")
            and s.get("category") not in ("Sports", "Exotics")]
    print(len(pick), "recurring series", flush=True)
    rows = []
    for i, s in enumerate(pick):
        d = get(f"{API}/markets?series_ticker={s['ticker']}&status=settled&limit=1000")
        for m in d.get("markets", []):
            vol = float(m.get("volume_fp") or 0)
            if vol < MIN_VOL or m.get("result") not in ("yes", "no"):
                continue
            rows.append(dict(ticker=m["ticker"], event=m["event_ticker"], series=s["ticker"], category=s.get("category"),
                             series_title=s.get("title"), frequency=s.get("frequency"), title=m.get("title"),
                             sub=m.get("yes_sub_title"), open_time=m.get("open_time"), close_time=m["close_time"],
                             result=m["result"], volume=vol))
        if i % 100 == 0:
            print(i, len(rows), flush=True)
        time.sleep(0.12)
    df = pd.DataFrame(rows)
    df["dur_h"] = (pd.to_datetime(df.close_time, utc=True, format="ISO8601") - pd.to_datetime(df.open_time, utc=True, format="ISO8601")).dt.total_seconds() / 3600
    df.to_parquet(ROOT / "data/survey_markets.parquet")
    print("saved", len(df), df.groupby("category").series.nunique().to_dict())


def quotes():
    df = pd.read_parquet(ROOT / "data/survey_markets.parquet")
    df = df[(df.dur_h >= 4) & ~df.series.str.startswith(DONE)]
    df["hz"] = (df.dur_h / 2).clip(2, HOURS)
    sv = df.groupby(["category", "series"]).volume.sum().reset_index()
    pick = sv.sort_values("volume", ascending=False).groupby("category").head(TOP_SERIES)
    df = df[df.series.isin(pick.series)]
    rng = np.random.default_rng(0)
    evs = []
    for s, g in df.groupby("series"):
        e = g.event.unique()
        evs += list(rng.choice(e, min(len(e), N_EVENTS), replace=False))
    df = df[df.event.isin(evs)]
    print(len(pick), "series,", len(evs), "events,", len(df), "markets", flush=True)
    RAW.mkdir(parents=True, exist_ok=True)
    out = []
    for i, (ev, g) in enumerate(df.groupby("event")):
        ser = g.series.iloc[0]
        closes = {r.ticker: ts(r.close_time) - r.hz * 3600 for r in g.itertuples()}     # per-market cutoff
        end = int(max(closes.values()))
        start = int(min(closes.values()) - 72 * 3600)
        f = RAW / f"{ev}.json"
        if f.exists():
            c = json.loads(f.read_text())
        else:
            c = get(f"{API}/series/{ser}/events/{ev}/candlesticks?start_ts={start}&end_ts={end}&period_interval=60")
            f.write_text(json.dumps(c)); time.sleep(0.12)
        q = {}
        for tk, cs in zip(c.get("market_tickers", []), c.get("market_candlesticks", [])):
            if tk not in closes:
                continue
            cs = [x for x in cs if x["end_period_ts"] <= closes[tk]]
            if cs:
                x = cs[-1]
                b, a = x.get("yes_bid", {}).get("close_dollars"), x.get("yes_ask", {}).get("close_dollars")
                q[tk] = (float(b) if b else np.nan, float(a) if a else np.nan)
        for r in g.itertuples():
            b, a = q.get(r.ticker, (np.nan, np.nan))
            out.append(dict(r._asdict(), bid=b, ask=a))
        if i % 500 == 0:
            print(i, "events", flush=True)
    pd.DataFrame(out).drop(columns=["Index"], errors="ignore").to_parquet(ROOT / "data/survey_quotes.parquet")
    print("saved quotes", len(out))


def fee(p):
    return np.array([float(probs.kalshi_fee(x)) for x in np.atleast_1d(p)])


def stats(t, side):
    t = t.copy()
    if side == "YES":
        t["price"], t["w"] = t.ask, t.won
    elif side == "NO":
        t["price"], t["w"] = 1 - t.bid, 1 - t.won
    else:                                              # maker: rest NO bid at 1-ask (sell YES at the ask)
        t["price"], t["w"] = 1 - t.ask, 1 - t.won
    t = t[(t.price > 0.01) & (t.price < 0.99)]
    if t.empty:
        return dict(n=0)
    t["cost"] = t.price + (fee(t.price.values) if side != "MAKER_NO" else 0.0175 * t.price * (1 - t.price))
    t["pnl"] = t.w - t.cost
    g = t.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
    idx = np.random.default_rng(0).integers(0, len(g), (800, len(g)))
    bs = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
    return dict(n=len(t), events=len(g), roi=t.pnl.sum() / t.cost.sum(), lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5))


def analyze():
    d = pd.read_parquet(ROOT / "data/survey_quotes.parquet")
    d = d[(d.bid > 0) & (d.ask < 1) & (d.ask > d.bid) & (d.ask - d.bid <= 0.10)].copy()
    d["won"] = (d.result == "yes").astype(float); d["mid"] = (d.bid + d.ask) / 2
    md = ["# Whole-Kalshi survey (quote 24h before close; markets open >= 48h; spread <= 10c)", "",
          f"{len(d):,} markets, {d.event.nunique():,} events, {d.series.nunique()} series.", ""]
    # 1) by category: calibration + strategies
    rows = []
    for cat, g in d.groupby("category"):
        if len(g) < 100:
            continue
        r = dict(category=cat, n=len(g), events=g.event.nunique(), calib_gap=g.won.mean() - g.mid.mean())
        for s in ("YES", "NO", "MAKER_NO"):
            x = stats(g, s); r[f"{s}_roi"] = x.get("roi"); r[f"{s}_ci"] = f"[{x.get('lo', np.nan):+.3f},{x.get('hi', np.nan):+.3f}]"
        for lo_, hi_, lab in ((0, .15, "longshots<=15c"), (.85, 1, "favs>=85c")):
            gg = g[(g.mid > lo_) & (g.mid <= hi_)]
            r[f"{lab}_hit-mid"] = gg.won.mean() - gg.mid.mean() if len(gg) >= 30 else np.nan
        rows.append(r)
    md += ["## By category", pd.DataFrame(rows).round(3).to_markdown(index=False), ""]
    # 2) price bands overall
    d["band"] = pd.cut(d.mid, [0, .05, .1, .2, .35, .5, .65, .8, .9, .95, 1])
    cal = d.groupby("band", observed=True).agg(n=("won", "size"), mid=("mid", "mean"), hit=("won", "mean"))
    cal["gap"] = cal.hit - cal.mid
    md += ["## Calibration, all categories", cal.round(3).to_markdown(), ""]
    # 3) series with the biggest, most robust edges (any strategy), split-half check
    d["close_ts"] = pd.to_datetime(d.close_time, utc=True, format="ISO8601")
    srows = []
    for ser, g in d.groupby("series"):
        if g.event.nunique() < 15:
            continue
        half = g.close_ts.median()
        for s in ("YES", "NO", "MAKER_NO"):
            for lo_, hi_ in ((0, 1), (0, .2), (.2, .8), (.8, 1)):
                gg = g[(g.mid > lo_) & (g.mid <= hi_)]
                if gg.event.nunique() < 12:
                    continue
                a = stats(gg, s)
                if a.get("n", 0) < 30:
                    continue
                h1, h2 = stats(gg[gg.close_ts < half], s), stats(gg[gg.close_ts >= half], s)
                srows.append(dict(series=ser, title=g.series_title.iloc[0][:45], category=g.category.iloc[0], side=s,
                                  yes_band=f"{lo_}-{hi_}", n=a["n"], events=a["events"], roi=a["roi"], lo=a["lo"], hi=a["hi"],
                                  roi_h1=h1.get("roi"), roi_h2=h2.get("roi")))
    sr = pd.DataFrame(srows)
    if sr.empty:
        sr = pd.DataFrame(columns=["series", "lo", "roi_h1", "roi_h2", "roi"])
    good = sr[(sr.lo > 0) & (sr.roi_h1 > 0) & (sr.roi_h2 > 0)].sort_values("roi", ascending=False)
    md += ["## Series x strategy with 95% CI above zero AND positive in both halves (candidates — many tests, expect some "
           "false positives)", good.round(3).to_markdown(index=False), "",
           f"(tested {len(sr)} series x strategy x band combinations)", ""]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/survey.md").write_text("\n".join(md))
    sr.to_parquet(ROOT / "data/survey_series_results.parquet")
    print("\n".join(md))


if __name__ == "__main__":
    {"list": list_markets, "list2": list_recurring, "quotes": quotes, "analyze": analyze}[sys.argv[1]]()
