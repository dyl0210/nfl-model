"""Kalshi daily high/low temperature markets vs a forecast model (leak-free backtest + live board).

Forecast = NBM station forecast (txn) from the 18Z run on the day BEFORE (issued ~19:15Z; Kalshi quote taken at 22:00Z).
Distribution of the settled CLI value:  actual ~ txn + bias_station  +  scale_station * t(df) noise.
bias/scale per station & kind (high/low) estimated ONLY from days before the evaluation split (shrunk to the pooled
value), df chosen on DEV log-loss. Probability of each Kalshi bracket from the integer-rounded distribution.
DEV = days before Nov 1, HOLD = Nov 1 onward (scored once).
  python3 weather/src/model.py backtest
  python3 weather/src/model.py live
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
SPLIT = pd.Timestamp("2026-11-01")
STN = {k: v[3:] for k, v in json.load(open(ROOT.parent / "eda/data/wx_stations.json")).items()}
RUN_H = 18


LST = {"ATL": -5, "AUS": -6, "BOS": -5, "DCA": -5, "DEN": -7, "DFW": -6, "EWR": -5, "HOU": -6, "LAS": -8, "LAX": -8,
       "MDW": -6, "MIA": -5, "MSP": -6, "MSY": -6, "NYC": -5, "OKC": -6, "PHL": -5, "PHX": -7, "SAN": -8, "SAT": -6,
       "SDF": -5, "SEA": -8, "SFO": -8, "TTN": -5}


def window_extremes(n):
    """Per (station, runtime, local date): max/min of the forecast hourly temps inside the CLI day
    (midnight-midnight local STANDARD time), which txn alone misses on frontal days."""
    n = n.copy()
    n["local"] = n.ftime + pd.to_timedelta(n.station.map(LST), unit="h")
    n["date"] = n.local.dt.normalize()
    return n.groupby(["station", "runtime", "date"]).tmp.agg(wmax="max", wmin="min", wn="size").reset_index()


def forecasts(run_h=RUN_H, n=None):
    if n is None:
        n = pd.read_parquet(ROOT / "data/nbs.parquet")
    n = n.copy()
    n["runtime"] = pd.to_datetime(n.runtime); n["ftime"] = pd.to_datetime(n.ftime)
    n = n[n.runtime.dt.hour == run_h]
    w = window_extremes(n)
    out = []
    for kind, fh, off in (("high", 0, 1), ("low", 12, 0)):
        x = n[(n.ftime.dt.hour == fh) & n.txn.notna()].copy()
        x["date"] = x.ftime.dt.normalize() - pd.Timedelta(days=off)
        x["lead"] = (x.date - x.runtime.dt.normalize()).dt.days
        x = x.merge(w, on=["station", "runtime", "date"], how="left")
        if kind == "high":
            x["gap"] = (x.wmax - x.txn).clip(lower=0).fillna(0)
            x["txn"] = x.txn + x.gap
        else:
            x["gap"] = (x.txn - x.wmin).clip(lower=0).fillna(0)
            x["txn"] = x.txn - x.gap
        x["frontal"] = (x.gap >= 2).astype(int)
        out.append(x.assign(kind=kind)[["station", "date", "kind", "lead", "txn", "xnd", "gap", "frontal", "runtime"]])
    return pd.concat(out)


def calib(c, f, before):
    """Per station/kind bias and error scale from days before `before` (lead 1), shrunk to pooled."""
    m = f[(f.lead == 1) & (f.date < before)].merge(c, on=["station", "date"])
    m["err"] = np.where(m.kind == "high", m.high, m.low) - m.txn
    g = m.groupby(["station", "kind", "frontal"]).err.agg(["mean", "std", "count"]).reset_index()
    pooled = m.groupby(["kind", "frontal"]).err.agg(["mean", "std"])
    k = 15
    pm = pooled.loc[list(zip(g.kind, g.frontal)), "mean"].values
    ps = pooled.loc[list(zip(g.kind, g.frontal)), "std"].values
    g["bias"] = (g["mean"].fillna(0) * g["count"] + pm * k) / (g["count"] + k)
    g["sd"] = np.sqrt((g["std"].fillna(0) ** 2 * g["count"] + ps ** 2 * k) / (g["count"] + k))
    return g[["station", "kind", "frontal", "bias", "sd"]]


def bracket_prob(mu, sd, df, lo, hi):
    """P(lo <= round(X) <= hi), X = mu + sd * t_df (scaled so its sd = sd)."""
    s = sd / np.sqrt(df / (df - 2)) if df < 100 else sd
    cdf = (lambda z: stats.t.cdf(z, df)) if df < 100 else stats.norm.cdf
    up = 1.0 if hi is None else cdf((hi + 0.5 - mu) / s)
    dn = 0.0 if lo is None else cdf((lo - 0.5 - mu) / s)
    return float(np.clip(up - dn, 1e-4, 1 - 1e-4))


def bounds(r):
    """Kalshi strike -> inclusive integer range [lo, hi] (None = open)."""
    if r.strike_type == "greater":
        return int(np.floor(r.floor)) + 1, None
    if r.strike_type == "less":
        return None, int(np.ceil(r.cap)) - 1
    return int(r.floor), int(r.cap)


def kalshi():
    rows = []
    for s in STN:
        f = ROOT.parent / f"eda/data/{s}.parquet"
        if f.exists():
            d = pd.read_parquet(f)
            d["station"] = STN[s]; d["kind"] = "high" if s.startswith("KXHIGH") else "low"
            rows.append(d)
    d = pd.concat(rows)
    d = d[d.result.isin(["yes", "no"]) & (d.bid > 0) & (d.ask < 1) & (d.ask > d.bid) & (d.ask - d.bid <= 0.10)].copy()
    d["date"] = pd.to_datetime(d.event.str.split("-").str[1], format="%y%b%d")
    d["won"] = (d.result == "yes").astype(float); d["mid"] = (d.bid + d.ask) / 2
    return d


def attach(d, f, cal, df):
    m = d.merge(f[f.lead == 1], on=["station", "date", "kind"]).merge(cal, on=["station", "kind", "frontal"])
    m["model"] = [bracket_prob(r.txn + r.bias, r.sd, df, *bounds(r)) for r in m.itertuples()]
    return m


def trade(z, thr):
    o = []
    for r in z.itertuples():
        for price, pp, w in ((r.ask, r.model, r.won), (1 - r.bid, 1 - r.model, 1 - r.won)):
            c = price + float(probs.kalshi_fee(price))
            if pp - c >= thr and 0.03 <= price <= 0.97:
                o.append(dict(event=r.event, price=price, cost=c, won=w, pnl=w - c))
    return pd.DataFrame(o)


def summ(t):
    if t.empty:
        return dict(bets=0)
    g = t.groupby("event").agg(p=("pnl", "sum"), c=("cost", "sum"))
    idx = np.random.default_rng(0).integers(0, len(g), (1000, len(g)))
    bs = g.p.values[idx].sum(1) / g.c.values[idx].sum(1)
    return dict(bets=len(t), days=t.event.nunique(), win=t.won.mean(), avg_price=t.price.mean(),
                roi=t.pnl.sum() / t.cost.sum(), ci95=f"[{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]")


def backtest():
    c = pd.read_parquet(ROOT / "data/cli.parquet"); c["date"] = pd.to_datetime(c.date)
    f = forecasts()
    d = kalshi()
    ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .005, .995)) + (1 - y) * np.log(1 - np.clip(q, .005, .995))))
    cal_dev = calib(c, f, SPLIT)                 # used for both DEV and HOLD (HOLD never sees its own errors)
    best = None
    for df in (4, 6, 10, 1000):
        m = attach(d[d.date < SPLIT], f, cal_dev, df)
        s = ll(m.model, m.won)
        if best is None or s < best[0]:
            best = (s, df)
    df = best[1]
    dev, hold = attach(d[d.date < SPLIT], f, cal_dev, df), attach(d[d.date >= SPLIT], f, cal_dev, df)
    md = ["# Kalshi daily temperature markets vs NBM forecast model (leak-free)", "",
          f"Kalshi quote: 22:00 UTC the day before. Forecast: NBM {RUN_H}Z run that day. t-dist df={df} (chosen on DEV). "
          f"Matched brackets: DEV {len(dev):,}, HOLD {len(hold):,}.", "",
          pd.DataFrame([dict(period=n, kalshi_mid=ll(z.mid, z.won), model=ll(z.model, z.won), n=len(z))
                        for n, z in (("DEV", dev), ("HOLD", hold))]).round(4).to_markdown(index=False), ""]
    from sklearn.linear_model import LogisticRegression
    lg = lambda q: np.log(np.clip(q, .005, .995) / (1 - np.clip(q, .005, .995)))
    lr = LogisticRegression(C=1.0).fit(np.column_stack([lg(dev.mid), lg(dev.model)]), dev.won)
    hb = lr.predict_proba(np.column_stack([lg(hold.mid), lg(hold.model)]))[:, 1]
    md += [f"Blend [logit Kalshi, logit model] on DEV: {np.round(lr.coef_[0], 3).tolist()}; HOLD blend {ll(hb, hold.won):.4f} "
           f"vs Kalshi {ll(hold.mid, hold.won):.4f}", ""]
    rows = []
    for thr in (0.03, 0.05, 0.08, 0.12):
        for n, z in (("DEV", dev), ("HOLD", hold)):
            rows.append(dict(thr=thr, period=n, **summ(trade(z, thr))))
    md += ["Taker bets when model - (price + fee) >= thr:", pd.DataFrame(rows).round(3).to_markdown(index=False), ""]
    rows = []
    for k in ("high", "low"):
        for n, z in (("DEV", dev), ("HOLD", hold)):
            zz = z[z.kind == k]
            rows.append(dict(kind=k, period=n, kalshi=ll(zz.mid, zz.won), model=ll(zz.model, zz.won), **summ(trade(zz, 0.05))))
    md += ["By market type (thr 5%):", pd.DataFrame(rows).round(4).to_markdown(index=False), ""]
    st = hold.groupby("station").apply(lambda z: pd.Series(dict(n=len(z), kalshi=ll(z.mid, z.won), model=ll(z.model, z.won))),
                                       include_groups=False)
    md += ["HOLD log-loss by station:", st.round(4).to_markdown(), ""]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/temp_backtest.md").write_text("\n".join(md))
    json.dump(dict(df=df), open(ROOT / "data/model_params.json", "w"))
    pd.concat([dev.assign(period="DEV"), hold.assign(period="HOLD")]).to_parquet(ROOT / "data/backtest_rows.parquet")
    print("\n".join(md))


def live():
    """Price today's/tomorrow's open brackets with the latest NBM run (refetched) and current calibration."""
    import io
    df = json.load(open(ROOT / "data/model_params.json"))["df"]
    c = pd.read_parquet(ROOT / "data/cli.parquet"); c["date"] = pd.to_datetime(c.date)
    cal = calib(c, forecasts(), pd.Timestamp.now().normalize())
    now = pd.Timestamp.now(tz="UTC")
    out = []
    for series, stn in STN.items():
        kind = "high" if series.startswith("KXHIGH") else "low"
        t = urllib.request.urlopen(urllib.request.Request(
            f"https://mesonet.agron.iastate.edu/cgi-bin/request/mos.py?station=K{stn}&model=NBS"
            f"&sts={(now - pd.Timedelta(hours=14)):%Y-%m-%dT%H:%MZ}&ets={now:%Y-%m-%dT%H:%MZ}&format=csv",
            headers={"User-Agent": "research-script"}), timeout=60).read().decode()
        n = pd.read_csv(io.StringIO(t))
        n = n[n.txn.notna()]; n["runtime"] = pd.to_datetime(n.runtime); n["ftime"] = pd.to_datetime(n.ftime)
        n = n[n.runtime == n.runtime.max()]
        fh, off = (0, 1) if kind == "high" else (12, 0)
        n = n[n.ftime.dt.hour == fh].assign(date=lambda z: z.ftime.dt.normalize() - pd.Timedelta(days=off))
        cb = cal[(cal.station == stn) & (cal.kind == kind)].iloc[0]
        for a in range(6):
            try:
                ms = json.load(urllib.request.urlopen(f"{API}/markets?series_ticker={series}&status=open&limit=100", timeout=30))["markets"]; break
            except Exception:
                time.sleep(3); ms = []
        for m in ms:
            date = pd.to_datetime(m["event_ticker"].split("-")[1], format="%y%b%d")
            fr = n[n.date == date]
            if fr.empty:
                continue
            r = pd.Series(dict(strike_type=m.get("strike_type"), floor=m.get("floor_strike"), cap=m.get("cap_strike")))
            p = bracket_prob(fr.txn.iloc[0] + cb.bias, cb.sd, df, *bounds(r))
            b, a = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
            if not (0 < a < 1) or b <= 0:
                continue
            out.append(dict(market=series, date=date.date(), bracket=m.get("yes_sub_title"), fcst=fr.txn.iloc[0],
                            mu=round(fr.txn.iloc[0] + cb.bias, 1), sd=round(cb.sd, 2), model=round(p, 3), bid=b, ask=a,
                            edge_yes=round(p - a - float(probs.kalshi_fee(a)), 3),
                            edge_no=round((1 - p) - (1 - b) - float(probs.kalshi_fee(1 - b)), 3),
                            run=str(n.runtime.max()), vol24=float(m.get("volume_24h_fp") or 0)))
        time.sleep(0.3)
    d = pd.DataFrame(out)
    d["best"] = d[["edge_yes", "edge_no"]].max(axis=1)
    (ROOT / "paper").mkdir(exist_ok=True)
    d.assign(logged_at=now).to_csv(ROOT / f"paper/temp_board_{now:%Y%m%d_%H%M}.csv", index=False)
    pd.set_option("display.width", 220)
    print(d.sort_values("best", ascending=False).head(25).to_string(index=False))


if __name__ == "__main__":
    {"backtest": backtest, "live": live}[sys.argv[1]]()
