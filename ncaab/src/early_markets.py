"""#5 Early Kalshi markets: are Kalshi's prices 18-36h before tip beatable?

Per matched game (Kalshi moneyline history + Pinnacle/Circa snapshots):
  early = earliest tradeable Kalshi candle >= 18h before the pre-tip cutoff (bid>1c, ask<99c, spread<=5c)
  late  = last tradeable candle at/before the cutoff;  final_fair = last sharp snapshot before cutoff.
Signals knowable AT the early time:
  model   = efficiency-ratings model probability (ratings use only games before game day)
  sharp_e = sharp fair from a snapshot taken at/before the early candle (only when one exists)
Tests: (1) is early Kalshi further from the final sharp line than late Kalshi? (2) do the signals predict
Kalshi's move from early to late? (3) buying early at the ask on a signal: expected value at the
final sharp line ("CLV") and realised ROI. Split DEV (games < Nov 16) / HOLD.
Writes reports/early_markets.md.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from kalshi_vs_sharp import nn  # noqa: E402


def tradeable(c):
    a, b = c.get("yes_ask", {}).get("close_dollars"), c.get("yes_bid", {}).get("close_dollars")
    if not a or not b:
        return None
    a, b = float(a), float(b)
    return (a, b) if (b > 0.01 and a < 0.99 and a - b <= 0.05) else None


def main():
    rows = pd.read_parquet(ROOT / "data/kalshi_vs_sharp_rows.parquet")
    kg = pd.read_parquet(ROOT / "data/kalshi_game.parquet").set_index("event")
    sh = pd.read_parquet(ROOT / "data/sharp_lines.parquet")
    sh = sh[sh.market == "h2h"].copy(); sh["snapshot"] = pd.to_datetime(sh.snapshot, utc=True)
    p = pd.read_parquet(ROOT / "data/preds.parquet"); p = p[p.season == p.season.max()].copy()
    p["day"] = p.date.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.date
    # Odds-API name -> ESPN name (both are full names; normalise and prefix-match)
    espn = sorted(set(p.home) | set(p.away))
    to_espn = lambda n: (sorted([e for e in espn if nn(e) == nn(n)] or [e for e in espn if nn(e).startswith(nn(n)[:8])], key=len) or [None])[0]
    out = []
    for r in rows.itertuples():
        if r.event not in kg.index:
            continue
        k = kg.loc[r.event]
        f = ROOT / f"data/kalshi_raw/{k.ticker}.json"
        if not f.exists():
            continue
        cutoff = pd.Timestamp(k.candle_end)
        cs = [(pd.Timestamp(c["end_period_ts"], unit="s", tz="UTC"), tradeable(c)) for c in json.loads(f.read_text()).get("candlesticks", [])]
        cs = [(t, q) for t, q in cs if q and t <= cutoff]
        early = [(t, q) for t, q in cs if (cutoff - t) >= pd.Timedelta(hours=18)]
        if not early or not cs:
            continue
        te, (ea, eb) = early[0]
        tl, (la, lb) = cs[-1]
        ser = sh[(sh.name == r.team) & (((sh.home == r.team) & (sh.away == r.opp)) | ((sh.home == r.opp) & (sh.away == r.team)))]
        ser = ser.groupby("snapshot").fair.mean().sort_index()
        fin = ser[ser.index <= cutoff]
        if fin.empty:
            continue
        pre = ser[ser.index <= te]
        t_e, o_e = to_espn(r.team), to_espn(r.opp)
        g = p[((p.home == t_e) & (p.away == o_e)) | ((p.home == o_e) & (p.away == t_e))]
        model = np.nan
        if len(g):
            g = g.iloc[0]; mu = g.pred_margin if g.home == t_e else -g.pred_margin
            model = norm.cdf(mu / 11.3)
        out.append(dict(event=r.event, date=r.commence, hours_early=(cutoff - te).total_seconds() / 3600,
                        early_ask=ea, early_bid=eb, early_mid=(ea + eb) / 2, late_mid=(la + lb) / 2,
                        final_fair=float(fin.iloc[-1]), sharp_early=float(pre.iloc[-1]) if len(pre) else np.nan,
                        model=model, won=r.won))
    x = pd.DataFrame(out)
    x["move"] = x.late_mid - x.early_mid
    md = ["# Early Kalshi CBB markets (18-36h before tip)", "",
          f"{len(x):,} games with an early tradeable Kalshi quote (median {x.hours_early.median():.0f}h before the "
          f"pre-tip cutoff). Sharp line already posted at the early time: {x.sharp_early.notna().mean():.0%}. "
          f"Model available: {x.model.notna().mean():.0%}.", "",
          "## 1. Is early Kalshi further from the final sharp line than late Kalshi?",
          f"- mean |early Kalshi − final sharp fair| = {(x.early_mid - x.final_fair).abs().mean():.4f}",
          f"- mean |late Kalshi − final sharp fair|  = {(x.late_mid - x.final_fair).abs().mean():.4f}",
          f"- mean |Kalshi move early→late| = {x.move.abs().mean():.4f}", ""]
    md += ["## 2. Do early signals predict Kalshi's move (early → late)?"]
    for sig in ("model", "sharp_early"):
        z = x[x[sig].notna()]
        if len(z) > 30:
            e = z[sig] - z.early_mid
            r_, pv = stats.pearsonr(e, z.move)
            md.append(f"- {sig}: n={len(z)}, corr(signal − early Kalshi, move) = {r_:+.3f} (p={pv:.3g}), "
                      f"slope {np.polyfit(e, z.move, 1)[0]:+.3f}")
    md.append("")

    def trades(z, sig, thr):
        o = []
        for r in z.itertuples():
            s_ = getattr(r, sig)
            if not np.isfinite(s_):
                continue
            for side, price, sp, fair, w in (("YES", r.early_ask, s_, r.final_fair, r.won),
                                             ("NO", 1 - r.early_bid, 1 - s_, 1 - r.final_fair, 1 - r.won)):
                if not 0.05 <= price <= 0.95:
                    continue
                c = price + float(probs.kalshi_fee(price))
                if sp - c >= thr:
                    o.append(dict(cost=c, clv=fair - c, won=w, pnl=w - c))
        return pd.DataFrame(o)

    def summ(t):
        if t.empty:
            return dict(bets=0)
        r = t.pnl / t.cost
        return dict(bets=len(t), avg_clv=t.clv.mean(), clv_pos=(t.clv > 0).mean(),
                    p_clv=stats.ttest_1samp(t.clv, 0).pvalue / 2 if t.clv.mean() > 0 else 1.0,
                    roi=t.pnl.sum() / t.cost.sum(), roi_ci95=1.96 * r.std(ddof=1) / np.sqrt(len(t)))

    split = pd.Timestamp("2026-11-16", tz="UTC")
    for sig in ("model", "sharp_early"):
        for per, z in (("DEV", x[x.date < split]), ("HOLD", x[x.date >= split])):
            t = pd.DataFrame([dict(thr=th, **summ(trades(z, sig, th))) for th in (0.0, 0.02, 0.05, 0.10)])
            md += [f"## 3. Buy early on `{sig}` — {per}", "`avg_clv` = final sharp fair − your cost (expected value "
                   "if the final sharp line is right).", t.round(4).to_markdown(index=False), ""]
    (ROOT / "reports/early_markets.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
