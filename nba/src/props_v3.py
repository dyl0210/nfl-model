"""NBA player props beyond steals/blocks: points, rebounds, assists, 3-pointers made, pts+reb+ast.
Same recipe as stocks_v2 (which found the steals edge): pre-game per-possession rate shrunk to the league rate,
tuned minutes projection, injury minutes redistribution (0.5), expected possessions from both teams' pace, opponent
per-possession conceded factor, negative-binomial count. Every feature uses only games BEFORE the one predicted.
Parameters tuned on DEV (games before Nov 16) per stat; HOLD scored once. Then compared with Kalshi pre-tip quotes
(taker + maker-NO bets, and the market+model blend), the same tests that validated steals.
  python3 nba/src/props_v3.py tune       -> nba/data/props_v3_params.json
  python3 nba/src/props_v3.py backtest   -> nba/reports/props_v3.md
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import nbinom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
from stocks_model import SPLIT, bets, kalshi_rows, norm as nname, summ  # noqa: E402
import stocks_v2 as S  # noqa: E402

STATS = {"pts": "KXNBAPTS", "reb": "KXNBAREB", "ast": "KXNBAAST", "tpm": "KXNBA3PT", "pra": "KXNBAPRA"}


def prep():
    box = pd.read_parquet(ROOT / "data/box.parquet")
    box["pra"] = box.pts.fillna(0) + box.reb.fillna(0) + box.ast.fillna(0)
    b = S.build(box, S.spreads_by_game())
    b["tpm"] = b.tpm.fillna(0.0); b["pra"] = b.pra.fillna(0.0)
    g = b.groupby("player")
    for c in ("pts", "tpm", "pra"):
        b[f"cum_{c}"] = g[c].cumsum() - b[c]
    # opponent conceded per possession, pre-game (team-level)
    t = b.groupby(["game", "team", "date"])[list(STATS)].sum().reset_index()
    t = t.merge(b[["game", "team", "gposs"]].drop_duplicates(["game", "team"]), on=["game", "team"])
    o = t.merge(t[["game", "team"] + list(STATS)], on="game", suffixes=("", "_c"))
    o = o[o.team != o.team_c].sort_values("date")            # *_c = what the OTHER team scored against `team`
    gg = o.groupby("team")
    for c in STATS:
        o[f"pre_conc_{c}"] = gg[f"{c}_c"].cumsum() - o[f"{c}_c"]
    o["pre_poss_def"] = gg.gposs.cumsum() - o.gposs
    oc = o[["game", "team"] + [f"pre_conc_{c}" for c in STATS] + ["pre_poss_def"]].rename(columns={"team": "team_o"})
    b = b.merge(oc, on=["game", "team_o"], how="left")
    return b


def league(b, before):
    x = b[(b.date < before) & b.played]
    tp = x.groupby(["game", "team"]).gposs.first().sum()
    return ({s: x[s].sum() / x["min"].sum() for s in STATS}, {s: x[s].sum() / tp for s in STATS})


def mu(b, stat, P, lr, lrp):
    proj = P["w_ewm"] * b[f"ewm{P['span']}"] + (1 - P["w_ewm"]) * b.avg_min
    tot = proj.groupby([b.game, b.team]).transform("sum")
    proj = np.minimum(proj + 0.5 * b.new_abs * proj / tot, 42)
    if P["blow"]:
        proj = proj * (1 - P["blow"] * np.clip(b.abs_spread.fillna(0) - 6, 0, None) * (proj > 26))
    ppm = S.LG["poss"] / 48
    kp = P["K"] * ppm
    rate = (b[f"cum_{stat}"] + kp * lr / ppm) / (b.cum_poss_on + kp)
    team_pace = (b.pre_gposs + 5 * S.LG["poss"]) / (b.n_pre + 5)
    opp_pace = (b.opp_pre_gposs + 5 * S.LG["poss"]) / (b.opp_n_pre + 5)
    m = rate * proj / 48 * (team_pace + opp_pace) / 2
    if P["opp"]:
        k = P["opp_k"] * 100
        conc = (b[f"pre_conc_{stat}"] + k * lrp) / (b.pre_poss_def + k)
        m = m * (conc / lrp) ** P["opp"]
    return m.clip(lower=0.05)


def loglik(b, stat, P, lr, lrp, ks):
    m = mu(b, stat, P, lr, lrp).values; R = P["R"]; ll = 0.0
    for k in ks:
        pk = np.clip(nbinom.sf(k - 1, R, R / (R + m)), 1e-4, 1 - 1e-4)
        y = b[stat].values >= k
        ll += -np.nanmean(y * np.log(pk) + (1 - y) * np.log(1 - pk))
    return ll / len(ks)


KS = {"pts": (10, 15, 20, 25, 30), "reb": (4, 6, 8, 10, 12), "ast": (2, 4, 6, 8, 10), "tpm": (1, 2, 3, 4, 5),
      "pra": (15, 20, 25, 30, 35, 40)}


def tune():
    b = prep()
    lr, lrp = league(b, SPLIT)
    dev, hold = S.evalset(b, b.date < SPLIT), S.evalset(b, b.date >= SPLIT)
    out, md = {}, ["# Props v3 tuning (mean log-loss over thresholds; DEV chooses, HOLD reported)", ""]
    for stat in STATS:
        base = dict(K=300, R=20, span=5, w_ewm=0.6, blow=0.0, opp=0, opp_k=10)
        grid = []
        for K in (100, 300, 900):
            for R in (5, 10, 20, 50, 200):
                grid.append({"K": K, "R": R})
        P = {**base, **min(grid, key=lambda q: loglik(dev, stat, {**base, **q}, lr[stat], lrp[stat], KS[stat]))}
        steps = [[{"span": s, "w_ewm": w} for s in (3, 5, 10) for w in (0.4, 0.6, 0.8, 1.0)],
                 [{"opp": a, "opp_k": k} for a in (0.5, 1.0) for k in (5, 10, 20)],
                 [{"blow": c} for c in (0.005, 0.01, 0.02)]]
        rows = [dict(step="base", **P, dev=loglik(dev, stat, P, lr[stat], lrp[stat], KS[stat]), hold=loglik(hold, stat, P, lr[stat], lrp[stat], KS[stat]))]
        cur = rows[0]["dev"]
        for i, grid in enumerate(steps):
            c = min(grid, key=lambda q: loglik(dev, stat, {**P, **q}, lr[stat], lrp[stat], KS[stat]))
            Q = {**P, **c}; d = loglik(dev, stat, Q, lr[stat], lrp[stat], KS[stat])
            keep = d < cur - 1e-4
            rows.append(dict(step=["minutes", "opponent", "blowout"][i], **Q, dev=d, hold=loglik(hold, stat, Q, lr[stat], lrp[stat], KS[stat]), kept=keep))
            if keep:
                P, cur = Q, d
        out[stat] = P
        md += [f"## {stat}", pd.DataFrame(rows).round(5).to_markdown(index=False), ""]
        print(stat, P, flush=True)
    json.dump(out, open(ROOT / "data/props_v3_params.json", "w"))
    (ROOT / "reports/props_v3_tuning.md").write_text("\n".join(md))


def backtest():
    b = prep()
    params = json.load(open(ROOT / "data/props_v3_params.json"))
    b["key"] = b.player.map(nname); b["day"] = b.date.dt.tz_convert("America/New_York").dt.date
    from sklearn.linear_model import LogisticRegression
    ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
    lg = lambda q: np.log(np.clip(q, .01, .99) / (1 - np.clip(q, .01, .99)))
    md = ["# NBA props v3 vs Kalshi (pre-tip quotes; DEV < Nov 16 <= HOLD)", ""]
    summary = []
    for stat, series in STATS.items():
        P = params[stat]
        parts = []
        for day, grp in b.groupby("day"):
            lr, lrp = league(b, pd.Timestamp(day).tz_localize("America/New_York"))
            if not lr[stat] == lr[stat]:
                continue
            parts.append(grp.assign(mu=mu(grp, stat, P, lr[stat], lrp[stat]).values))
        bb = pd.concat(parts); bb = bb[(bb.cum_games >= 3) & bb.mu.notna()]
        try:
            d = kalshi_rows(series)
        except Exception as e:
            md += [f"## {stat}: no Kalshi data ({e})", ""]; continue
        d["key"] = d.player.map(nname)
        d["day"] = (d.date + pd.Timedelta(hours=1)).dt.tz_convert("America/New_York").dt.date
        x = d.merge(bb[["key", "day", "mu"]], on=["key", "day"]).dropna(subset=["k"])
        x["model"] = nbinom.sf(x.k.astype(int).values - 1, P["R"], P["R"] / (P["R"] + x.mu.values))
        dev, hold = x[x.date < SPLIT], x[x.date >= SPLIT]
        if len(dev) < 50 or len(hold) < 50:
            md += [f"## {stat}: too few matched rows ({len(dev)}/{len(hold)})", ""]; continue
        lrm = LogisticRegression(C=1.0).fit(np.column_stack([lg(dev.mid), lg(dev.model)]), dev.won)
        hb = lrm.predict_proba(np.column_stack([lg(hold.mid), lg(hold.model)]))[:, 1]
        md += [f"## {stat} ({series})  params {P}", f"matched {len(x):,} (DEV {len(dev):,} / HOLD {len(hold):,})",
               pd.DataFrame([dict(period=n, kalshi=ll(z.mid, z.won), model=ll(z.model, z.won), avg_mid=z.mid.mean(),
                                  avg_model=z.model.mean(), hit=z.won.mean()) for n, z in (("DEV", dev), ("HOLD", hold))]).round(4).to_markdown(index=False),
               f"blend weights [Kalshi, model] {np.round(lrm.coef_[0], 3).tolist()}; HOLD blend {ll(hb, hold.won):.4f} vs Kalshi {ll(hold.mid, hold.won):.4f}", ""]
        rows = []
        for kind in ("taker", "maker_NO"):
            for thr in (0.02, 0.04, 0.06):
                for n, z in (("DEV", dev), ("HOLD", hold), ("HOLD blend", hold.assign(model=hb))):
                    s = summ(bets(z, thr, kind)); rows.append(dict(kind=kind, thr=thr, period=n, **s))
                    if n != "DEV":
                        summary.append(dict(stat=stat, kind=kind, thr=thr, period=n, **s))
        md += [pd.DataFrame(rows).round(3).to_markdown(index=False), ""]
        x.to_parquet(ROOT / f"data/props_v3_{stat}_kalshi.parquet")
    md = md[:2] + ["## HOLD summary (out-of-sample)", "", pd.DataFrame(summary).round(3).to_markdown(index=False), ""] + md[2:]
    (ROOT / "reports/props_v3.md").write_text("\n".join(md)); print("\n".join(md[:60]))


if __name__ == "__main__":
    {"tune": tune, "backtest": backtest}[sys.argv[1]]()
