"""Exploratory data analysis + unsupervised learning (thread tip 3).

Part A  - descriptive: score distributions, key numbers, market accuracy over time.
Part B  - where does the closing line miss? cover rates by segment (descriptive only;
          every segment here is a *hypothesis*, not a result).
Part C  - unsupervised: PCA of pre-game matchup features; KMeans team "styles"
          from prior-season profiles, and whether style matchups relate to line misses.
Part D  - turn the most interesting patterns into a short, pre-registered hypothesis
          list and test them walk-forward: DEV 2010-2021, HOLD 2022-2026, Holm-corrected.

Writes reports/eda.md.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
md = []


def h(t): md.extend(["", f"## {t}", ""])
def tbl(df, **k): md.append(df.to_markdown(**k))
def say(s): md.append(s)


def cover_table(d, by):
    r = d.result - d.spread_line
    x = d.assign(home_cover=(r > 0).astype(float).where(r != 0), miss=r)
    g = x.groupby(by, observed=True).agg(games=("miss", "size"), home_cover=("home_cover", "mean"),
                                         mean_miss=("miss", "mean"))
    # binomial p-value of home cover rate vs 50% (pushes excluded)
    g["p"] = [stats.binomtest(int(round(c * n)), int(n), 0.5).pvalue if n else np.nan
              for c, n in zip(g.home_cover, x.groupby(by, observed=True).home_cover.count())]
    return g.round(3)


def main():
    df = pd.read_parquet(ROOT / "data/features.parquet")
    g = pd.read_csv(ROOT / "data/games.csv")
    g = g[g.season >= 2006]
    df = df.merge(g[["game_id", "gametime", "weekday", "surface", "temp", "roof"]], on="game_id", how="left")
    d = df[df.result.notna() & df.spread_line.notna()].copy()
    d["miss"] = d.result - d.spread_line
    d["tmiss"] = d.total - d.total_line

    md.append("# Exploratory analysis & unsupervised learning")
    say(f"{len(d)} completed games 2006-2026 with closing lines. `miss` = actual home margin − closing "
        "spread (positive = home beat the line). Segment p-values in Part B are **unadjusted** — "
        "with this many slices some will look significant by chance; Part D is where they get tested.")

    # ---------------- Part A ----------------
    h("A1. Margin key numbers (share of all games)")
    vc = d.result.abs().value_counts(normalize=True).sort_index()
    tbl(vc.loc[[1, 2, 3, 4, 6, 7, 10, 14, 17]].rename("share").to_frame().round(3).T)
    say("\n3 and 7 dominate — half-point moves across them are worth far more than elsewhere, "
        "so a linear model's point edge is not a probability edge. Our models ignore this.")

    h("A2. How accurate is the market, by era?")
    d["era"] = pd.cut(d.season, [2005, 2010, 2015, 2020, 2026], labels=["06-10", "11-15", "16-20", "21-26"])
    era = d.groupby("era", observed=True).agg(
        games=("miss", "size"), spread_mae=("miss", lambda x: x.abs().mean()),
        mean_miss=("miss", "mean"), home_win=("result", lambda x: (x > 0).mean()),
        avg_spread=("spread_line", "mean"), total_mae=("tmiss", lambda x: x.abs().mean()),
        over_rate=("tmiss", lambda x: (x > 0).sum() / (x != 0).sum()),
        avg_total=("total_line", "mean"), avg_points=("total", "mean"))
    tbl(era.round(3))
    say("\nHome-field advantage has shrunk (average spread and home win rate both fall over time); the "
        "market has tracked it. A model with a fixed home-field term would be stale — ours learns it "
        "from training seasons, which lag by construction.")

    h("A3. Distribution of the line's miss")
    say(f"Spread miss: mean {d.miss.mean():+.2f}, median {d.miss.median():+.1f}, sd {d.miss.std():.2f}, "
        f"skew {stats.skew(d.miss):+.2f}. Total miss: mean {d.tmiss.mean():+.2f}, median "
        f"{d.tmiss.median():+.1f}, sd {d.tmiss.std():.2f}, skew {stats.skew(d.tmiss):+.2f}.")
    say("Totals misses are right-skewed (blowout shootouts), so a mean-fitting model drifts toward "
        "overs even though the median miss is ~0 — this is exactly the over bias the audit found.")

    # ---------------- Part B ----------------
    h("B1. Home cover rate by closing spread")
    d["spread_bucket"] = pd.cut(d.spread_line, [-30, -7, -3.5, -0.5, 0.5, 3.5, 7, 30],
                                labels=["home dog 7+", "home dog 4-7", "home dog 1-3", "pick",
                                        "home fav 1-3", "home fav 4-7", "home fav 7+"])
    tbl(cover_table(d, "spread_bucket"))
    h("B2. By game context")
    d["short_rest"] = np.select([d.rest_diff <= -3, d.rest_diff >= 3], ["home rest -3+", "home rest +3+"], "even")
    d["slot"] = np.where(d.weekday.isin(["Thursday", "Monday"]) | (d.gametime >= "20:00"), "primetime", "day")
    d["season_part"] = pd.cut(d.week, [0, 4, 9, 14, 18, 30], labels=["wk1-4", "wk5-9", "wk10-14", "wk15-18", "post"])
    for col in ["div", "short_rest", "slot", "season_part", "dome", "neutral"]:
        say(f"\n**{col}**\n"); tbl(cover_table(d, col))
    h("B3. Totals: over rate by closing total and environment")
    d["total_bucket"] = pd.cut(d.total_line, [0, 40, 44, 48, 52, 70])
    d["cold"] = np.where((d.dome == 0) & (d.temp <= 32), "freezing outdoor", "other")
    for col in ["total_bucket", "dome", "cold", "slot", "div"]:
        x = d[d.tmiss != 0].groupby(col, observed=True).tmiss.agg(
            games="size", over_rate=lambda s: (s > 0).mean(), mean_miss="mean")
        x["p"] = [stats.binomtest(int(r * n), int(n), .5).pvalue for r, n in zip(x.over_rate, x.games)]
        say(f"\n**{col}**\n"); tbl(x.round(3))

    # correlations
    h("B4. Which pre-game features correlate with the line's miss? (|r| ranked)")
    feats = [c for c in df.columns if c.startswith(("diff_", "elo_diff", "rest_diff", "h_off", "a_off",
                                                    "h_def", "a_def", "h_qb", "a_qb"))]
    cr = pd.DataFrame({"r_margin": d[feats].corrwith(d.result), "r_miss": d[feats].corrwith(d.miss)})
    cr["p_miss"] = [stats.pearsonr(d[f], d.miss).pvalue for f in feats]
    tbl(cr.reindex(cr.r_miss.abs().sort_values(ascending=False).index).head(12).round(4))
    say("\nFeatures correlate strongly with the margin (r ≈ 0.3–0.4) but almost not at all with the "
        "*miss* (|r| < 0.05): the line already contains what these features know. That is the whole "
        "story of the backtest in one table.")

    # ---------------- Part C: unsupervised ----------------
    h("C1. PCA of pre-game matchup features")
    mf = ["elo_diff", "diff_epa", "diff_epa_n", "diff_sr", "diff_pass_epa", "diff_rush_epa",
          "sum_epa", "sum_sr", "sum_pass_epa", "sum_rush_epa", "rest_diff"]
    Z = StandardScaler().fit_transform(d[mf])
    pca = PCA(n_components=5).fit(Z)
    P = pca.transform(Z)
    load = pd.DataFrame(pca.components_.T, index=mf, columns=[f"PC{i+1}" for i in range(5)]).round(2)
    tbl(load)
    say("\n" + pd.DataFrame({"explained_var": pca.explained_variance_ratio_.round(3),
                             "r_with_spread": [np.corrcoef(P[:, i], d.spread_line)[0, 1].round(3) for i in range(5)],
                             "r_with_miss": [np.corrcoef(P[:, i], d.miss)[0, 1].round(4) for i in range(5)],
                             "r_with_total_miss": [np.corrcoef(P[:, i], d.tmiss)[0, 1].round(4) for i in range(5)]},
                            index=load.columns).to_markdown())
    say("\nPC1 is 'which team is better' (it *is* the spread, r≈0.9); PC2 is 'how much offense is in "
        "this game' (tracks the total). No component carries information about the line's miss. "
        "(PCA here is fit on all games — fine for description, not used for prediction.)")

    h("C2. KMeans team styles (from prior-season profile)")
    tg = pd.read_parquet(ROOT / "data/team_games.parquet")
    prof_cols = ["epa", "pass_epa", "rush_epa", "pass_rate", "sr"]
    off = tg.groupby(["season", "posteam"])[prof_cols].mean().add_prefix("o_")
    dfn = tg.groupby(["season", "defteam"])[["epa", "pass_epa", "rush_epa"]].mean().add_prefix("d_")
    dfn.index.names = ["season", "posteam"]
    prof = off.join(dfn).reset_index().rename(columns={"posteam": "team"})
    X = StandardScaler().fit_transform(prof.drop(columns=["season", "team"]))
    best = None
    for k in range(3, 7):
        km = KMeans(k, n_init=20, random_state=0).fit(X)
        from sklearn.metrics import silhouette_score
        s = silhouette_score(X, km.labels_)
        best = (s, k, km) if best is None or s > best[0] else best
    s, k, km = best
    prof["style"] = km.labels_
    cent = prof.groupby("style")[[c for c in prof.columns if c.startswith(("o_", "d_"))]].mean().round(3)
    cent["teams"] = prof.groupby("style").size()
    say(f"Chose k={k} by silhouette ({s:.3f} — low; NFL team-seasons don't form crisp clusters).")
    tbl(cent)
    ex = prof.sort_values("season").groupby("style").tail(4)[["season", "team", "style"]]
    say("\nRecent examples per style: " + "; ".join(
        f"style {st}: " + ", ".join(f"{r.team} {r.season}" for r in grp.itertuples())
        for st, grp in ex.groupby("style")))
    # matchup analysis using PRIOR season style (known pre-game)
    prof["season_next"] = prof.season + 1
    ps = prof[["season_next", "team", "style"]].rename(columns={"season_next": "season"})
    m = d.merge(ps.rename(columns={"team": "home", "style": "h_style"}), on=["season", "home"]) \
         .merge(ps.rename(columns={"team": "away", "style": "a_style"}), on=["season", "away"])
    ct = m.groupby(["h_style", "a_style"]).agg(games=("miss", "size"), mean_miss=("miss", "mean"),
                                               mean_tmiss=("tmiss", "mean")).round(2)
    f_s = stats.f_oneway(*[x.miss.values for _, x in m.groupby(["h_style", "a_style"])])
    f_t = stats.f_oneway(*[x.tmiss.values for _, x in m.groupby(["h_style", "a_style"])])
    say(f"\nStyle-matchup grid ({len(ct)} cells, {len(m)} games). ANOVA of spread miss across cells: "
        f"F={f_s.statistic:.2f}, p={f_s.pvalue:.3f}; total miss: F={f_t.statistic:.2f}, p={f_t.pvalue:.3f}.")
    tbl(ct.unstack("a_style")["mean_miss"])
    d = d.merge(ps.rename(columns={"team": "home", "style": "h_style"}), on=["season", "home"], how="left") \
         .merge(ps.rename(columns={"team": "away", "style": "a_style"}), on=["season", "away"], how="left")

    # ---------------- Part D: pre-registered hypotheses ----------------
    h("D. Hypotheses from the exploration, tested walk-forward")
    say("Each rule is a fixed bet (no fitting except H6, which learns cell means from earlier seasons "
        "only). Holm correction across all 6 on DEV. A rule only 'passes' if DEV is significant after "
        "correction **and** HOLD is profitable.")
    r = d.miss
    rules = {
        "H1 bet home dogs of 7+": (d.spread_line <= -7, "home"),
        "H2 bet road favourites": (d.spread_line < 0, "away"),
        "H3 bet under in totals 48+": (d.total_line >= 48, "under"),
        "H4 bet under in primetime": (d.slot == "primetime", "under"),
        "H5 bet home with 3+ extra rest": (d.rest_diff >= 3, "home"),
    }
    rows = []

    def grade(mask, side, frame):
        f = frame[mask]
        if side in ("home", "away"):
            mm = (f.result - f.spread_line) * (1 if side == "home" else -1)
            odds = f.home_spread_odds if side == "home" else f.away_spread_odds
        else:
            mm = (f.total - f.total_line) * (1 if side == "over" else -1)
            odds = f.over_odds if side == "over" else f.under_odds
        o = odds.fillna(-110).values
        win_pay = np.where(o > 0, o / 100, 100 / -o)
        pnl = np.where(mm == 0, 0, np.where(mm > 0, win_pay, -1))
        n, w = int((mm != 0).sum()), int((mm > 0).sum())
        return n, w, pnl.mean() if len(pnl) else np.nan

    for name, (mask, side) in rules.items():
        for per, rng in (("DEV", (2010, 2021)), ("HOLD", (2022, 2026))):
            sel = mask & d.season.between(*rng)
            n, w, roi = grade(sel, side, d)
            rows.append(dict(rule=name, period=per, bets=n, win_pct=w / n, roi=roi,
                             p=stats.binomtest(w, n, .5238, alternative="greater").pvalue))
    # H6: style-matchup cell means learned walk-forward
    pnl6 = {"DEV": [], "HOLD": []}
    for s_ in range(2010, 2027):
        tr = d[(d.season < s_) & d.h_style.notna() & d.a_style.notna()]
        te = d[(d.season == s_) & d.h_style.notna() & d.a_style.notna()]
        cell = tr.groupby(["h_style", "a_style"]).miss.agg(["mean", "size"])
        te = te.join(cell, on=["h_style", "a_style"])
        te = te[(te["size"] >= 40) & (te["mean"].abs() >= 1.0)]
        for side in ("home", "away"):
            sel = (te["mean"] > 0) if side == "home" else (te["mean"] < 0)
            f = te[sel]
            mm = (f.result - f.spread_line) * (1 if side == "home" else -1)
            pnl6["DEV" if s_ <= 2021 else "HOLD"] += list(np.where(mm == 0, 0, np.where(mm > 0, 0.909, -1)))
    for per, p_ in pnl6.items():
        p_ = np.array(p_); n = int((p_ != 0).sum()); w = int((p_ > 0).sum())
        rows.append(dict(rule="H6 style-matchup cell means", period=per, bets=n,
                         win_pct=w / max(n, 1), roi=p_.mean() if len(p_) else np.nan,
                         p=stats.binomtest(w, n, .5238, alternative="greater").pvalue if n else np.nan))
    res = pd.DataFrame(rows)
    dev = res[res.period == "DEV"].copy()
    order = dev.p.argsort().values
    holm = np.empty(len(dev)); m_ = len(dev); running = 0
    for rank, i in enumerate(order):
        running = max(running, min(1, (m_ - rank) * dev.p.values[i])); holm[i] = running
    dev["p_holm"] = holm
    res = res.merge(dev[["rule", "p_holm"]], on="rule")
    res["passes"] = res.groupby("rule").apply(
        lambda x: bool((x[x.period == "DEV"].p_holm < .05).any() and (x[x.period == "HOLD"].roi > 0).any()),
        include_groups=False).reindex(res.rule).values
    tbl(res.round(4), index=False)

    h("What the exploration says")
    say(open(ROOT / "src/eda_conclusions.md").read() if (ROOT / "src/eda_conclusions.md").exists() else "")
    (ROOT / "reports/eda.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
