"""Do PFF-style unit grades (built from pbp in unit_grades.py) add information?

Same protocol as before: walk-forward, DEV 2010-2021 / HOLD 2022-2026, DM tests on squared
error, plus the Tuesday-line movement test (2020-2026) — the market's weak spot.
Writes reports/units.md.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import backtest as bt

ROOT = Path(__file__).resolve().parents[1]
CTX = ["neutral", "div", "rest_diff"]
BASE = ["elo_diff", "diff_epa", "diff_epa_n", "diff_sr", "diff_pass_epa", "diff_rush_epa"] + CTX
U = ["u_run_epa", "u_run_sr", "u_stuff", "u_expl_run", "u_sack_rate", "u_hit_rate", "u_expl_pass",
     "u_early_pass_epa"]
US = ["usum_run_epa", "usum_expl_run", "usum_sack_rate", "usum_expl_pass", "usum_early_pass_epa"]
SIDE = {"base": BASE, "units": BASE + U}
TOT = {"tbase": bt.TOT_FEATS, "tunits": bt.TOT_FEATS + US}


def dm(e1, e2):
    d = e1 ** 2 - e2 ** 2
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    return t, 2 * stats.t.sf(abs(t), len(d) - 1)


def main():
    df = pd.read_parquet(ROOT / "data/features.parquet").merge(
        pd.read_parquet(ROOT / "data/unit_feats.parquet"), on="game_id")
    md = ["# Unit-grade features (run O/D, pass pro/rush) — experiment", "",
          "Negative dm_t = first model more accurate. Unit grades are EW ratings from play-by-play "
          "(stuff rate, explosive runs/passes, sack & QB-hit rates, early-down pass EPA).", ""]
    for label, seasons in (("DEV 2010-21", range(2010, 2022)), ("HOLD 2022-26", range(2022, 2027))):
        s = bt.walk_forward(df, seasons, "spread_line", "result", SIDE)
        t = bt.walk_forward(df, seasons, "total_line", "total", TOT)
        rows = []
        for a, b, fr, y in (("pred_units_raw", "pred_base_raw", s, "result"),
                            ("pred_units_resid", "pred_base_resid", s, "result"),
                            ("pred_units_resid", "spread_line", s, "result"),
                            ("pred_tunits_raw", "pred_tbase_raw", t, "total"),
                            ("pred_tunits_resid", "pred_tbase_resid", t, "total"),
                            ("pred_tunits_resid", "total_line", t, "total")):
            tt, p = dm(fr[y] - fr[a], fr[y] - fr[b])
            rows.append(dict(compare=f"{a} vs {b}", rmse_a=np.sqrt(((fr[y] - fr[a]) ** 2).mean()),
                             rmse_b=np.sqrt(((fr[y] - fr[b]) ** 2).mean()), dm_t=tt, p=p))
        md += [f"## {label}", pd.DataFrame(rows).round(4).to_markdown(index=False), ""]

    # Tuesday-line test: does adding units make the model better at predicting line movement?
    el = pd.read_csv(ROOT / "data/early_lines.csv")
    d2 = df.merge(el, on="game_id", how="left")
    d2 = d2[d2.game_type == "REG"]
    rows = []
    for name, feats in SIDE.items():
        out = []
        for season in range(2020, 2027):
            tr = d2[(d2.season < season) & d2.result.notna() & d2.spread_line.notna()]
            te = d2[(d2.season == season) & d2.result.notna() & d2.early_spread.notna()].copy()
            te_in = te.copy(); te_in["spread_line"] = te_in.early_spread
            te["pred"] = bt.fit_predict(tr, te_in, feats, "result", "raw", "spread_line")
            out.append(te)
        o = pd.concat(out)
        edge = o.pred - o.early_spread; move = o.spread_line - o.early_spread
        r, p = stats.pearsonr(edge, move)
        rows.append(dict(model=f"{name}_raw", games=len(o), r_edge_vs_move=r,
                         slope=np.polyfit(edge, move, 1)[0], p=p,
                         rmse=np.sqrt(((o.result - o.pred) ** 2).mean())))
    md += ["## Tuesday line → close: does model edge predict the move? (2020-26)",
           pd.DataFrame(rows).round(4).to_markdown(index=False), ""]
    (ROOT / "reports/units.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
