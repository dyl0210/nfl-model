"""NHL totals backtest: bottom-up model goal distributions vs Kalshi pre-game totals (KXNHLTOTAL) and team totals
(KXNHLTEAMTOTAL). Kalshi counts regulation + OT goals, a shootout = 1 goal to the winner -> model final total =
regulation goals + 1 if tied after regulation (that extra goal goes to home with the fitted OT/SO home-win prob).
Model parameters were fit on 2024-25 only; Kalshi quotes are 2026-27 (all out-of-sample). Quote = close - 3.5h.
  python3 nhl/src/totals_test.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(ROOT.parent / "eda/src"))
import model as M  # noqa: E402
import probs  # noqa: E402
from analyze import load  # noqa: E402

FIX = {"LA": "LAK", "NJ": "NJD", "SJ": "SJS", "TB": "TBL"}


def model_dists():
    pr = json.load(open(ROOT / "data/model_params.json"))
    g, _ = M.build(pr["params"])
    g = g.dropna(subset=["h_r_ev_xgf", "a_r_ev_xgf"]).reset_index(drop=True)
    th = np.array(pr.get("theta_full", pr["theta"])); act = pr.get("active", [])
    lh, la = M.lambdas(g, th[:5], list(zip(act, th[7:])))
    _, _, joint = M.outcome_probs(lh, la, th[5] * (g.roll_tie.values / 0.21), th[6])
    return g, joint, th[6]


def p_total_over(joint, i, line, ot_home):
    n = joint.shape[0]; J = joint[:, :, i]
    h, a = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    tot = h + a + (h == a)
    return float(J[tot > line].sum())


def p_team_over(joint, i, line, home, ot_home):
    n = joint.shape[0]; J = joint[:, :, i]
    h, a = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    if home:
        mine, extra = h, ot_home
    else:
        mine, extra = a, 1 - ot_home
    tie = h == a
    p = J[(~tie) & (mine > line)].sum() + J[tie & (mine > line)].sum() + J[tie & (mine + 1 > line) & (mine <= line)].sum() * extra
    return float(p)


def match(g, code):
    day, rest = code[:7], code[7:]
    z = g[g.day == day]
    for r in z.itertuples():
        a = [k for k, v in FIX.items() if v == r.away] + [r.away]; h = [k for k, v in FIX.items() if v == r.home] + [r.home]
        if any(x + y == rest for x in a for y in h):
            return r.Index, r
    return None, None


def bets(d, thr):
    o = []
    for r in d.itertuples():
        for price, p, w in ((r.ask, r.model, r.won), (1 - r.bid, 1 - r.model, 1 - r.won)):
            c = price + float(probs.kalshi_fee(price))
            if p - c >= thr and 0.05 <= price <= 0.95:
                o.append(dict(game=r.game, cost=c, pnl=w - c))
    return pd.DataFrame(o)


def summ(t):
    if t.empty:
        return dict(bets=0)
    gg = t.groupby("game").agg(p=("pnl", "sum"), c=("cost", "sum"))
    idx = np.random.default_rng(0).integers(0, len(gg), (1000, len(gg)))
    bs = gg.p.values[idx].sum(1) / gg.c.values[idx].sum(1)
    return dict(bets=len(t), games=t.game.nunique(), roi=t.pnl.sum() / t.cost.sum(),
                ci95=f"[{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]")


def main():
    g, joint, ot_home = model_dists()
    g["day"] = pd.to_datetime(g.date).dt.strftime("%y%b%d").str.upper()
    rows = []
    for s in ("KXNHLTOTAL", "KXNHLTEAMTOTAL"):
        d = load(s)
        for r in d.itertuples():
            i, gm = match(g, r.event.split("-")[1])
            if gm is None:
                continue
            line = float(r.floor) if r.floor == r.floor else float(r.ticker.split("-")[-1]) - 0.5
            if s == "KXNHLTOTAL":
                p = p_total_over(joint, i, line, ot_home); kind = "game total"
            else:
                tcode = FIX.get(r.ticker.split("-")[-1].rstrip("0123456789"), r.ticker.split("-")[-1].rstrip("0123456789"))
                if tcode not in (gm.home, gm.away):
                    continue
                p = p_team_over(joint, i, line, tcode == gm.home, ot_home); kind = "team total"
            rows.append(dict(kind=kind, game=gm.game, date=gm.date, line=line, model=p, bid=r.bid, ask=r.ask, mid=r.mid, won=r.won))
    x = pd.DataFrame(rows)
    ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
    x["date"] = pd.to_datetime(x.date)
    half = x.date.median()
    md = ["# NHL totals: bottom-up model vs Kalshi (2026-27, out-of-sample)", ""]
    for k, z in x.groupby("kind"):
        a, b = z[z.date < half], z[z.date >= half]
        md += [f"## {k}: {len(z)} markets, {z.game.nunique()} games",
               f"log-loss Kalshi {ll(z.mid, z.won):.4f} | model {ll(z.model, z.won):.4f}; avg model {z.model.mean():.3f}, "
               f"avg Kalshi mid {z.mid.mean():.3f}, actual {z.won.mean():.3f}", ""]
        rr = []
        for thr in (0.02, 0.04, 0.06, 0.10):
            for nm, zz in (("1st half", a), ("2nd half", b), ("all", z)):
                rr.append(dict(thr=thr, period=nm, **summ(bets(zz, thr))))
        md += [pd.DataFrame(rr).round(3).to_markdown(index=False), ""]
    (ROOT / "reports/totals_vs_kalshi.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
