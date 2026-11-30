"""#4 Kalshi secondary CBB markets (1st-half total, 1st-half spread, team totals) vs a fair value
DERIVED from the latest Pinnacle/Circa full-game spread+total taken before the Kalshi price.

Derivation (fitted on 9,890 games 2024-26, data/secondary_calib.json):
  1H total  ~ N(0.471 * full_total_mean,              sd 9.97)
  1H margin ~ N(0.534 * full_margin_mean,             sd 9.19)
  team pts  ~ N(1.004 * (full_total ± full_margin)/2, sd 10.09)
full_total_mean / full_margin_mean come from the sharp line + its no-vig price (as in kalshi_lines_vs_sharp).
Buy YES/NO on Kalshi when fair - (price + taker fee) >= thr. DEV Nov 1-15 / HOLD Nov 16+.
Calibration by strike distance is reported first (checks the derivation itself).
Writes reports/secondary_vs_sharp.md.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from kalshi_vs_sharp import match_team, summ  # noqa: E402

FULL_SD = {"spread": 11.28, "total": 16.65}


def main():
    cal = json.loads((ROOT / "data/secondary_calib.json").read_text())
    k = pd.read_parquet(ROOT / "data/kalshi_secondary.parquet")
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
        w = sh[(sh.snapshot <= ce) & (sh.snapshot >= ce - pd.Timedelta(hours=14)) & (sh.commence >= ce)
               & (((sh.home == t) & (sh.away == o)) | ((sh.home == o) & (sh.away == t)))]
        if w.empty:
            continue
        w = w[w.snapshot == w.snapshot.max()]
        sp, ov = w[(w.market == "spreads") & (w.name == t)], w[(w.market == "totals") & (w.name == "Over")]
        if sp.empty or ov.empty:
            continue
        mu_m_t = float(np.mean([-x.point + FULL_SD["spread"] * norm.ppf(np.clip(x.fair, .02, .98)) for x in sp.itertuples()]))
        mu_tot = float(np.mean([x.point + FULL_SD["total"] * norm.ppf(np.clip(x.fair, .02, .98)) for x in ov.itertuples()]))
        sub = r.yes_sub or ""
        if r.kind == "h1_total":
            m = re.search(r"Over ([\d.]+)", sub)
            if not m:
                continue
            S = float(m.group(1)); mu, sd = cal["h1_total_ratio"] * mu_tot, cal["h1_total_sd"]
        elif r.kind == "h1_spread":
            m = re.match(r"(.+?) wins by over ([\d.]+)", sub)
            if not m:
                continue
            team = match_team(m.group(1), [t, o]); S = float(m.group(2))
            if team is None:
                continue
            mu = cal["h1_margin_ratio"] * (mu_m_t if team == t else -mu_m_t); sd = cal["h1_margin_sd"]
        else:
            m = re.match(r"(.+?) over ([\d.]+)", sub)
            if not m:
                continue
            team = match_team(m.group(1), [t, o]); S = float(m.group(2))
            if team is None:
                continue
            mm = mu_m_t if team == t else -mu_m_t
            mu, sd = cal["team_ratio"] * (mu_tot + mm) / 2, cal["team_sd"]
        fair = 1 - norm.cdf((S - mu) / sd)
        rows.append(dict(kind=r.kind, event=r.event, strike=S, mu=mu, dist=S - mu, fair=fair, yes_ask=r.yes_ask,
                         yes_bid=r.yes_bid, won=float(r.result == "yes"), commence=w.commence.iloc[0]))
    x = pd.DataFrame(rows)
    x["mid"] = (x.yes_ask + x.yes_bid) / 2
    md = ["# Kalshi secondary CBB markets vs fair value derived from Pinnacle/Circa", "",
          f"Tradeable strikes matched: {len(x):,} {x.kind.value_counts().to_dict()}.", ""]
    x["db"] = pd.cut(x.dist.abs(), [-0.1, 2, 4, 7, 99], labels=["0-2", "2-4", "4-7", "7+"])
    c = x.groupby(["kind", "db"], observed=True).agg(n=("won", "size"), won=("won", "mean"), derived_fair=("fair", "mean"),
                                                     kalshi_mid=("mid", "mean"))
    md += ["## Calibration (derived fair vs Kalshi vs outcome) by strike distance from the derived mean",
           c.round(4).to_markdown(), "",
           f"Mean |Kalshi mid − derived fair| = {(x.mid - x.fair).abs().mean():.4f} "
           f"(full-game ladders were ~0.005).", ""]

    def trades(z, thr):
        out = []
        for r in z.itertuples():
            for side, price, p, won in (("YES", r.yes_ask, r.fair, r.won == 1), ("NO", 1 - r.yes_bid, 1 - r.fair, r.won == 0)):
                if not 0.05 <= price <= 0.95:
                    continue
                cost = price + float(probs.kalshi_fee(price))
                if p - cost >= thr:
                    out.append(dict(side=side, price=price, cost=cost, edge=p - cost, won=won, pnl=(1 - cost) if won else -cost))
        return pd.DataFrame(out)

    split = pd.Timestamp("2026-11-16", tz="UTC")
    for kind in ("h1_total", "h1_spread", "team_total"):
        z = x[x.kind == kind]
        if z.empty:
            continue
        dev, hold = z[z.commence < split], z[z.commence >= split]
        gr = pd.DataFrame([dict(thr=t, **summ(trades(dev, t))) for t in (0.0, 0.02, 0.04, 0.06)])
        md += [f"## {kind} — DEV (Nov 1-15)", gr.round(4).to_markdown(index=False), ""]
        ok = gr[gr.bets >= 80]
        if len(ok):
            thr = float(ok.sort_values("roi", ascending=False).thr.iloc[0])
            md += [f"### HOLD (Nov 16+) scored once, thr {thr:.0%}", pd.DataFrame([summ(trades(hold, thr))]).round(4).to_markdown(index=False), ""]
    (ROOT / "reports/secondary_vs_sharp.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
