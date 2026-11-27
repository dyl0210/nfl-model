"""Does adding pre-game injury features help? Same walk-forward protocol, 2013+ only.

Train from 2013; DEV test seasons 2016-2021; HOLD 2022-2026.
Every model (with and without injuries) is run on exactly the same games, and the
leaky actual-starter QB-change flag is dropped everywhere here.
Significance: Diebold-Mariano style paired t-test on squared errors vs. the closing line
and vs. the same model without injuries.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import backtest as bt

ROOT = Path(__file__).resolve().parents[1]
DEV, HOLD = range(2016, 2022), range(2022, 2027)
G = ["qb", "ol", "skill", "front", "db"]
CTX = ["neutral", "div", "rest_diff"]
BASE = ["elo_diff", "diff_epa", "diff_epa_n", "diff_sr", "diff_pass_epa", "diff_rush_epa"] + CTX
INJ_SIDE = [f"d_inj_{g}" for g in G]
INJ_TOT = ["s_inj_qb", "s_inj_ol", "s_inj_skill", "s_inj_def"]
SIDE = {"base": BASE, "inj": BASE + INJ_SIDE, "elo": ["elo_diff"] + CTX,
        "elo_inj": ["elo_diff"] + CTX + INJ_SIDE}
TOT_BASE = [f for f in bt.TOT_FEATS]
TOT = {"tbase": TOT_BASE, "tinj": TOT_BASE + INJ_TOT}


def load():
    df = pd.read_parquet(ROOT / "data/features.parquet")
    inj = pd.read_parquet(ROOT / "data/injury_feats.parquet")
    inj[["season", "week"]] = inj[["season", "week"]].astype(int)
    for side, team in (("h", "home"), ("a", "away")):
        x = inj.rename(columns={c: f"{side}_{c}" for c in inj.columns if c.startswith("inj_")})
        df = df.merge(x.rename(columns={"team": team}), on=["season", "week", team], how="left")
    cols = [c for c in df.columns if c.startswith(("h_inj_", "a_inj_"))]
    df[cols] = df[cols].fillna(0.0)
    for g in G:   # positive = home healthier
        df[f"d_inj_{g}"] = df[f"a_inj_{g}"] - df[f"h_inj_{g}"]
    df["s_inj_qb"] = df.h_inj_qb + df.a_inj_qb
    df["s_inj_ol"] = df.h_inj_ol + df.a_inj_ol
    df["s_inj_skill"] = df.h_inj_skill + df.a_inj_skill
    df["s_inj_def"] = df.h_inj_front + df.a_inj_front + df.h_inj_db + df.a_inj_db
    return df[df.season >= 2013].copy()


def dm(e1, e2):
    d = e1 ** 2 - e2 ** 2
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    return t, 2 * stats.t.sf(abs(t), len(d) - 1)


def report(te, target, market, cols, pairs):
    rows = []
    for c in [market] + cols:
        e = te[target] - te[c]
        rows.append(dict(model=c, rmse=np.sqrt((e ** 2).mean()), mae=e.abs().mean()))
    out = pd.DataFrame(rows)
    tests = []
    for a, b in pairs:
        t, p = dm(te[target] - te[a], te[target] - te[b])
        tests.append(dict(compare=f"{a} vs {b}", dm_t=t, p=p))
    return out, pd.DataFrame(tests)


def main():
    df = load()
    md = ["# Injury features experiment", "",
          f"Games 2013+; DEV {DEV.start}-{DEV.stop - 1}, HOLD {HOLD.start}-{HOLD.stop - 1}. "
          "Negative dm_t = first model more accurate.", ""]
    for label, seasons in (("DEV", DEV), ("HOLD", HOLD)):
        s = bt.walk_forward(df, seasons, "spread_line", "result", SIDE)
        t = bt.walk_forward(df, seasons, "total_line", "total", TOT)
        sc = [f"pred_{m}_{k}" for m in SIDE for k in ("raw", "resid")]
        tc = [f"pred_{m}_{k}" for m in TOT for k in ("raw", "resid")]
        acc, tests = report(s, "result", "spread_line", sc, [
            ("pred_inj_raw", "pred_base_raw"), ("pred_elo_inj_raw", "pred_elo_raw"),
            ("pred_inj_resid", "pred_base_resid"), ("pred_elo_inj_resid", "pred_elo_resid"),
            ("pred_elo_inj_resid", "spread_line"), ("pred_inj_resid", "spread_line")])
        tacc, ttests = report(t, "total", "total_line", tc, [
            ("pred_tinj_resid", "pred_tbase_resid"), ("pred_tinj_resid", "total_line")])
        bets = []
        for c in ["pred_base_resid", "pred_inj_resid", "pred_elo_resid", "pred_elo_inj_resid"]:
            for thr in (1.0, 2.0):
                bets.append(dict(model=c, thr=thr, **bt.summarize(bt.grade_sides(s, c, thr))))
        for c in ["pred_tbase_resid", "pred_tinj_resid"]:
            for thr in (1.0, 2.0):
                bets.append(dict(model=c, thr=thr, **bt.summarize(bt.grade_totals(t, c, thr))))
        md += [f"## {label} — sides accuracy ({len(s)} games)", acc.round(3).to_markdown(index=False), "",
               ttl := f"## {label} — sides significance", tests.round(4).to_markdown(index=False), "",
               f"## {label} — totals accuracy", tacc.round(3).to_markdown(index=False), "",
               f"## {label} — totals significance", ttests.round(4).to_markdown(index=False), "",
               f"## {label} — betting (closing line)", pd.DataFrame(bets).round(4).to_markdown(index=False), ""]
        if label == "DEV":
            # injury coefficients on the full DEV training span, for interpretability
            from sklearn.linear_model import LinearRegression
            d = df[(df.season < HOLD.start) & df.result.notna() & df.spread_line.notna()]
            lr = LinearRegression().fit(d[INJ_SIDE + ["spread_line"]], d.result)
            coef = pd.Series(lr.coef_, INJ_SIDE + ["spread_line"]).round(3)
            lr2 = LinearRegression().fit(d[INJ_SIDE], d.result - d.spread_line)
            coef2 = pd.Series(lr2.coef_, INJ_SIDE).round(3)
            md += ["## Points per 1.0 'full-time starter missing' (2013-2021)",
                   pd.DataFrame({"margin_coef": coef[INJ_SIDE], "beyond_line_coef": coef2}).to_markdown(), ""]
    (ROOT / "reports/injuries.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
