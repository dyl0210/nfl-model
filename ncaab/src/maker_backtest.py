"""Maker (limit-order) backtest on Kalshi men's CBB moneylines.

Every hour before tip (from Kalshi's hourly candles, up to 36h before), using the latest Pinnacle/Circa
no-vig fair price available AT THAT HOUR (snapshots 11 AM / 6 PM ET; no look-ahead):
  - post a YES bid at floor(fair - cushion) and a NO bid (= YES offer) at ceil(fair + cushion)
  - a bid fills only if a trade printed STRICTLY THROUGH it during that hour (price.low < bid for YES,
    price.high > offer for the NO side) — touching isn't enough (queue priority).
  - one fill per side per game, held to settlement; orders cancelled at the leak-safe cutoff
    (min(listed start, close - 3h)).
Fees: none, and a maker fee of 0.0175*P*(1-P) per contract (a quarter of the taker rate) — check
Kalshi's current schedule for the market you trade.
Adverse selection: compare each fill's fair price with the last sharp fair before tip.
Split: games before Nov 16 = DEV, after = HOLD. Writes reports/maker_backtest.md.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
CUSHIONS = [0.01, 0.02, 0.03, 0.04, 0.05, 0.07]


def maker_fee(p):
    return float(np.ceil(0.0175 * p * (1 - p) * 100 * 100) / 100 / 100)   # per contract, rounded up to 0.01c


def sharp_series(sh, team, opp):
    s = sh[(sh.name == team) & (((sh.home == team) & (sh.away == opp)) | ((sh.home == opp) & (sh.away == team)))]
    return s.groupby("snapshot").fair.mean().sort_index()


def main():
    rows = pd.read_parquet(ROOT / "data/kalshi_vs_sharp_rows.parquet")      # matched games: event, team, opp
    kg = pd.read_parquet(ROOT / "data/kalshi_game.parquet").set_index("event")
    sh = pd.read_parquet(ROOT / "data/sharp_lines.parquet")
    sh = sh[sh.market == "h2h"].copy(); sh["snapshot"] = pd.to_datetime(sh.snapshot, utc=True)
    sims = []
    for r in rows.itertuples():
        if r.event not in kg.index:
            continue
        k = kg.loc[r.event]
        f = ROOT / f"data/kalshi_raw/{k.ticker}.json"
        if not f.exists():
            continue
        cs = json.loads(f.read_text()).get("candlesticks", [])
        cutoff = pd.Timestamp(k.candle_end)
        ser = sharp_series(sh, r.team, r.opp)
        if ser.empty:
            continue
        final_fair = ser[ser.index <= cutoff].iloc[-1] if (ser.index <= cutoff).any() else np.nan
        won = 1.0 if k.result == "yes" else 0.0
        for cush in CUSHIONS:
            fill_yes = fill_no = None
            for c in cs:
                end = pd.Timestamp(c["end_period_ts"], unit="s", tz="UTC")
                start = end - pd.Timedelta(hours=1)
                if end > cutoff:
                    break
                avail = ser[ser.index <= start]            # sharp info known when the hour began
                if avail.empty:
                    continue
                fair = float(avail.iloc[-1])
                pr = c.get("price", {})
                lo, hi = pr.get("low_dollars"), pr.get("high_dollars")
                if lo is None or hi is None:
                    continue
                lo, hi = float(lo), float(hi)
                bid = np.floor((fair - cush) * 100) / 100
                offer = np.ceil((fair + cush) * 100) / 100
                if fill_yes is None and 0.02 <= bid and lo < bid:
                    fill_yes = (bid, fair, end)
                if fill_no is None and offer <= 0.98 and hi > offer:
                    fill_no = (offer, fair, end)
            for side, fill in (("YES", fill_yes), ("NO", fill_no)):
                if not fill:
                    continue
                px, fair_at, t = fill
                if side == "YES":
                    cost, p_fair, p_final, w = px, fair_at, final_fair, won
                else:   # selling YES at `px` == buying NO at 1 - px
                    cost, p_fair, p_final, w = 1 - px, 1 - fair_at, 1 - final_fair, 1 - won
                sims.append(dict(event=r.event, date=r.commence, cushion=cush, side=side, cost=cost,
                                 fair_at_fill=p_fair, fair_final=p_final, won=w,
                                 pnl0=w - cost, pnl_fee=w - cost - maker_fee(cost),
                                 edge_at_fill=p_fair - cost, drift=p_final - p_fair))
    s = pd.DataFrame(sims)
    s.to_parquet(ROOT / "data/maker_fills.parquet")

    def summ(t, col):
        r = t[col] / t.cost
        return dict(fills=len(t), games=t.event.nunique(), avg_cost=t.cost.mean(), exp_edge_at_fill=t.edge_at_fill.mean(),
                    drift_after_fill=t.drift.mean(), win_rate=t.won.mean(), roi=t[col].sum() / t.cost.sum(),
                    roi_ci95=1.96 * r.std(ddof=1) / np.sqrt(len(t)) if len(t) > 1 else np.nan,
                    p=stats.ttest_1samp(r, 0).pvalue / 2 if t[col].sum() > 0 and len(t) > 2 else 1.0)

    split = pd.Timestamp("2026-11-16", tz="UTC")
    md = ["# Maker (limit-order) backtest — Kalshi men's CBB moneylines vs Pinnacle/Circa fair", "",
          f"{rows.event.nunique():,} games with Kalshi hourly history and a sharp line. Fills require a trade "
          "strictly through your price. `exp_edge_at_fill` = sharp fair − price when filled; `drift_after_fill` = "
          "how much the sharp fair moved (in your favour if +) between the fill and tip — negative = adverse selection.", ""]
    for col, lab in (("pnl0", "no maker fee"), ("pnl_fee", "maker fee 0.0175·P·(1−P)")):
        for per, z in (("DEV (Nov 1-15)", s[s.date < split]), ("HOLD (Nov 16+)", s[s.date >= split]), ("ALL", s)):
            t = pd.DataFrame([dict(cushion=c, **summ(g, col)) for c, g in z.groupby("cushion")])
            md += [f"## {per} — {lab}", t.round(4).to_markdown(index=False), ""]
    (ROOT / "reports/maker_backtest.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
