"""Kalshi men's CBB spread/total ladders vs Pinnacle/Circa — backtest.

For each Kalshi strike ("Team wins by over S", "Over T points"), the fair probability comes from the
latest sharp snapshot at/before the Kalshi price: the sharp line + its no-vig price give the market's
mean, then a normal with the empirical spread of results around the line (margin sd 11.28, total sd
16.65, measured on 2024-26 games) gives P(outcome beats the strike). Buy YES or NO on Kalshi when
fair - (price + fee) >= thr. Split Nov 1-15 DEV / Nov 16+ HOLD. Results reported by distance of the
strike from the sharp line, to expose any bias from the assumed spread.
Writes reports/kalshi_lines_vs_sharp.md.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from kalshi_vs_sharp import match_team, summ  # noqa: E402

SD = {"spread": 11.28, "total": 16.65}


def main():
    k = pd.read_parquet(ROOT / "data/kalshi_lines.parquet")
    g = pd.read_parquet(ROOT / "data/kalshi_vs_sharp_rows.parquet")
    code2 = {e.split("-", 1)[1]: (t, o) for e, t, o in zip(g.event, g.team, g.opp)}
    sh = pd.read_parquet(ROOT / "data/sharp_lines.parquet")
    sh["snapshot"] = pd.to_datetime(sh.snapshot, utc=True); sh["commence"] = pd.to_datetime(sh.commence, utc=True)
    rows = []
    for r in k.itertuples():
        code = r.event.split("-", 1)[1]
        if code not in code2 or not (0.01 < r.yes_bid and r.yes_ask < 0.99 and r.yes_ask - r.yes_bid <= 0.05):
            continue
        t, o = code2[code]
        ce = pd.Timestamp(r.candle_end)
        win = sh[(sh.snapshot <= ce) & (sh.snapshot >= ce - pd.Timedelta(hours=14)) & (sh.commence >= ce)
                 & (((sh.home == t) & (sh.away == o)) | ((sh.home == o) & (sh.away == t)))]
        if win.empty:
            continue
        win = win[win.snapshot == win.snapshot.max()]
        if r.kind == "spread":
            m = re.match(r"(.+?) wins by over ([\d.]+)", r.yes_sub or "")
            if not m:
                continue
            team = match_team(m.group(1), [t, o]); S = float(m.group(2))
            sp = win[(win.market == "spreads") & (win.name == team)]
            if sp.empty or team is None:
                continue
            # team handicap p: team covers p  <=>  margin > -p ; mean margin mu = -p + sd*Phi^-1(fair)
            mus = [-row.point + SD["spread"] * norm.ppf(np.clip(row.fair, 0.02, 0.98)) for row in sp.itertuples()]
            mu = float(np.mean(mus)); line = float(-sp.point.mean())
            fair = 1 - norm.cdf((S - mu) / SD["spread"])
        else:
            m = re.search(r"Over ([\d.]+)", r.yes_sub or "")
            if not m:
                continue
            S = float(m.group(1))
            ov = win[(win.market == "totals") & (win.name == "Over")]
            if ov.empty:
                continue
            mus = [row.point + SD["total"] * norm.ppf(np.clip(row.fair, 0.02, 0.98)) for row in ov.itertuples()]
            mu = float(np.mean(mus)); line = float(ov.point.mean())
            fair = 1 - norm.cdf((S - mu) / SD["total"])
        rows.append(dict(kind=r.kind, event=r.event, ticker=r.ticker, strike=S, sharp_line=line, dist=S - line,
                         fair=fair, yes_ask=r.yes_ask, yes_bid=r.yes_bid, won=float(r.result == "yes"),
                         commence=win.commence.iloc[0]))
    x = pd.DataFrame(rows)
    x["mid"] = (x.yes_ask + x.yes_bid) / 2
    md = ["# Kalshi men's CBB spread & total ladders vs Pinnacle/Circa", "",
          f"Tradeable Kalshi strikes matched to a prior sharp snapshot: {len(x):,} "
          f"({x.kind.value_counts().to_dict()}), {x.event.nunique():,} game-markets.", ""]
    # calibration of OUR fair vs Kalshi mid vs outcome, by distance bucket (checks the assumed sd)
    x["dist_bucket"] = pd.cut(x.dist.abs(), [-0.1, 2, 5, 9, 99], labels=["0-2", "2-5", "5-9", "9+"])
    cal = x.groupby(["kind", "dist_bucket"], observed=True).agg(n=("won", "size"), won=("won", "mean"),
                                                                sharp_fair=("fair", "mean"), kalshi_mid=("mid", "mean"))
    md += ["## Calibration by strike distance from the sharp line", "If `sharp_fair` drifts from `won` at far "
           "strikes, the assumed spread is off (fake edges there).", cal.round(4).to_markdown(), ""]

    def trades(z, thr):
        out = []
        for r in z.itertuples():
            for side, price, p, w in (("YES", r.yes_ask, r.fair, r.won == 1), ("NO", 1 - r.yes_bid, 1 - r.fair, r.won == 0)):
                if not 0.05 <= price <= 0.95:
                    continue
                cost = price + float(probs.kalshi_fee(price))
                if p - cost >= thr:
                    out.append(dict(kind=r.kind, side=side, price=price, cost=cost, edge=p - cost, won=w,
                                    pnl=(1 - cost) if w else -cost, dist=abs(r.dist)))
        return pd.DataFrame(out)

    split = pd.Timestamp("2026-11-16", tz="UTC")
    for kind in ("spread", "total"):
        z = x[x.kind == kind]
        dev, hold = z[z.commence < split], z[z.commence >= split]
        gr = pd.DataFrame([dict(thr=t, **summ(trades(dev, t))) for t in (0.0, 0.02, 0.04, 0.06, 0.08)])
        md += [f"## {kind.upper()} — DEV (Nov 1-15)", gr.round(4).to_markdown(index=False), ""]
        ok = gr[gr.bets >= 100]
        if len(ok):
            thr = float(ok.sort_values("roi", ascending=False).thr.iloc[0])
            h = trades(hold, thr)
            md += [f"### HOLD (Nov 16+) scored once, thr {thr:.0%}", pd.DataFrame([summ(h)]).round(4).to_markdown(index=False), ""]
            if len(h):
                h["dist_b"] = pd.cut(h.dist, [-0.1, 2, 5, 9, 99])
                md += [pd.DataFrame({str(k_): summ(v) for k_, v in h.groupby("dist_b", observed=True)}).T.round(4).to_markdown(), ""]
    (ROOT / "reports/kalshi_lines_vs_sharp.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
