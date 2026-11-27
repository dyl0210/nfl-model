"""Starting-QB research: does the market mis-price QB changes?

1. QB-game table from pbp: dropbacks (incl. sacks & scrambles) and EPA per QB per game.
2. Pre-game QB rating: QB's career EPA/dropback (exponentially weighted, half-life 250
   dropbacks of experience), shrunk toward replacement level by sample size.
3. For each game: rating of the actual starter (games.csv qb ids) vs the rating of the QB
   who played the team's previous games ("what the team's stats reflect").
   qb_delta < 0 means a downgrade (e.g. backup in).
4. Tests: (a) is the closing-line miss correlated with qb_delta (market under/over-reacts)?
          (b) on QB-change games, how far does the line move Tuesday→close, and is the
              close still wrong in a consistent direction?
Writes data/qb_ratings.parquet, reports/qb.md.

The starting QB is generally known before kickoff (and usually by midweek), so using the
actual starter is fair for bets placed once the starter is announced.
"""
import io
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{y}.parquet"
PRIOR_DB = 300        # shrinkage strength (dropbacks)
REPLACEMENT = -0.10   # EPA/dropback of a typical backup (set from data below if available)


def qb_games():
    f = ROOT / "data/qb_games.parquet"
    if f.exists():
        return pd.read_parquet(f)
    out = []
    for y in range(2006, 2027):
        raw = urllib.request.urlopen(URL.format(y=y), timeout=180).read()
        p = pq.read_table(io.BytesIO(raw), columns=["game_id", "season", "week", "posteam",
                                                     "qb_dropback", "epa", "id", "name"]).to_pandas()
        p = p[(p.qb_dropback == 1) & p.epa.notna() & p.id.notna()]
        g = p.groupby(["game_id", "season", "week", "posteam", "id"]).agg(
            db=("epa", "size"), epa=("epa", "sum"), name=("name", "first")).reset_index()
        out.append(g); print(y, len(g), flush=True)
    q = pd.concat(out, ignore_index=True)
    q.to_parquet(f)
    return q


def build():
    q = qb_games()
    g = pd.read_csv(ROOT / "data/games.csv")
    g = g[g.season >= 2006].copy()
    g["gameday"] = pd.to_datetime(g.gameday)
    g = g.sort_values(["gameday", "game_id"])
    qg = q.set_index("game_id")
    # running per-QB career totals (pre-game)
    db, ep = {}, {}
    team_qb_epa = {}   # team -> EW EPA/dropback of whoever played QB (what team ratings saw)
    last_starter = {}  # team -> previous game's starting QB id
    rows = []

    def rating(pid):
        n, e = db.get(pid, 0.0), ep.get(pid, 0.0)
        return (e + PRIOR_DB * REPLACEMENT) / (n + PRIOR_DB), n

    for r in g.itertuples(index=False):
        rec = dict(game_id=r.game_id)
        for side, team, qid in (("h", r.home_team, r.home_qb_id), ("a", r.away_team, r.away_qb_id)):
            rt, n = rating(qid) if pd.notna(qid) else (REPLACEMENT, 0)
            base = team_qb_epa.get(team, rt)
            rec[f"{side}_qb_rating"], rec[f"{side}_qb_db"] = rt, n
            rec[f"{side}_qb_delta"] = rt - base
            prev = last_starter.get(team)
            # clean swap measure: new starter vs previous starter, both rated pre-game
            rec[f"{side}_qb_swap"] = (rt - rating(prev)[0]) if (prev is not None and prev != qid) else 0.0
        rows.append(rec)
        if pd.isna(r.result) or r.game_id not in qg.index:
            continue
        last_starter[r.home_team], last_starter[r.away_team] = r.home_qb_id, r.away_qb_id
        x = qg.loc[[r.game_id]]
        for team in (r.home_team, r.away_team):
            t = x[x.posteam == team]
            if t.empty:
                continue
            tot_db, tot_ep = t.db.sum(), t.epa.sum()
            # team-level EW of QB play (half-life ~4 games), weighted by dropbacks
            prev = team_qb_epa.get(team, tot_ep / tot_db)
            team_qb_epa[team] = 0.84 * prev + 0.16 * (tot_ep / tot_db)
            for pid, d_, e_ in zip(t.id, t.db, t.epa):
                # experience-weighted career: decay old dropbacks slowly
                db[pid] = db.get(pid, 0.0) * 0.998 ** d_ + d_
                ep[pid] = ep.get(pid, 0.0) * 0.998 ** d_ + e_
    out = pd.DataFrame(rows)
    out.to_parquet(ROOT / "data/qb_ratings.parquet")
    return out


def analyse():
    df = pd.read_parquet(ROOT / "data/features.parquet").merge(
        pd.read_parquet(ROOT / "data/qb_ratings.parquet"), on="game_id")
    d = df[df.result.notna() & df.spread_line.notna()].copy()
    d["miss"] = d.result - d.spread_line
    d["qb_edge"] = d.h_qb_delta - d.a_qb_delta          # + = home QB situation improved more
    d["any_change"] = (d.h_qb_change + d.a_qb_change) > 0
    md = ["# Starting QB research", "",
          "`qb_delta` = starter's pre-game rating − EW rating of the team's recent QB play "
          "(EPA/dropback). Negative = downgrade (backup in). `miss` = result − closing spread.", ""]

    # how many points is a QB downgrade worth, and does the line capture it?
    for label, sub in (("all games", d), ("QB-change games", d[d.any_change])):
        X = sub[["qb_edge", "spread_line"]]
        b_margin = np.polyfit(sub.qb_edge, sub.result, 1)[0]
        r, p = stats.pearsonr(sub.qb_edge, sub.miss)
        slope = np.polyfit(sub.qb_edge, sub.miss, 1)[0]
        md.append(f"- **{label}** (n={len(sub)}): margin per +0.1 EPA/db QB edge = {b_margin * 0.1:+.2f} pts; "
                  f"closing-line miss per +0.1 = {slope * 0.1:+.2f} pts (r={r:+.3f}, p={p:.3f})")
    md.append("")
    # bucketed: big downgrades
    c = d[d.any_change].copy()
    c["bucket"] = pd.cut(c.qb_edge, [-1, -0.15, -0.05, 0.05, 0.15, 1],
                         labels=["home much worse", "home worse", "similar", "home better", "home much better"])
    t = c.groupby("bucket", observed=True).agg(games=("miss", "size"), mean_miss=("miss", "mean"),
                                               home_cover=("miss", lambda m: (m > 0).sum() / (m != 0).sum()))
    t["p"] = [stats.ttest_1samp(c[c.bucket == b].miss, 0).pvalue for b in t.index]
    md += ["## QB-change games: does the close get it right?", t.round(3).to_markdown(), ""]
    # era split for stability
    c["era"] = np.where(c.season <= 2016, "2006-16", "2017-26")
    e = c.groupby("era").apply(lambda x: pd.Series({
        "games": len(x), "slope_per_0.1": np.polyfit(x.qb_edge, x.miss, 1)[0] * 0.1,
        "p": stats.pearsonr(x.qb_edge, x.miss)[1]}), include_groups=False)
    md += ["## Stability by era (QB-change games)", e.round(3).to_markdown(), ""]

    # Tuesday → close on QB-change games
    el = pd.read_csv(ROOT / "data/early_lines.csv")
    m = c.merge(el, on="game_id")
    if len(m):
        m["move"] = m.spread_line - m.early_spread
        r, p = stats.pearsonr(m.qb_edge, m.move)
        r2, p2 = stats.pearsonr(m.qb_edge, m.result - m.early_spread)
        md += ["## Tuesday line on QB-change games (2020-26)",
               f"n={len(m)}. Line move Tuesday→close per +0.1 QB edge: "
               f"{np.polyfit(m.qb_edge, m.move, 1)[0] * 0.1:+.2f} pts (r={r:+.3f}, p={p:.4f}). "
               f"Tuesday-line miss per +0.1: {np.polyfit(m.qb_edge, m.result - m.early_spread, 1)[0] * 0.1:+.2f} "
               f"(r={r2:+.3f}, p={p2:.4f}).", ""]
    # ---- clean swap measure ----
    d["swap"] = d.h_qb_swap - d.a_qb_swap
    sw = d[d.swap != 0].copy()
    md += ["## Clean measure: new starter vs previous starter (rating difference, EPA/db)", ""]
    for lab, sub in (("all swaps", sw), ("2006-16", sw[sw.season <= 2016]), ("2017-26", sw[sw.season > 2016])):
        b = np.polyfit(sub.swap, sub.result - sub.spread_line, 1)[0] * 0.1
        r, p = stats.pearsonr(sub.swap, sub.result - sub.spread_line)
        md.append(f"- {lab} (n={len(sub)}): closing-line miss per +0.1 swap = {b:+.2f} pts (r={r:+.3f}, p={p:.3f})")
    md.append("")
    sw["bucket"] = pd.cut(sw.swap, [-2, -0.15, -0.05, 0.05, 0.15, 2],
                          labels=["home big downgrade", "home downgrade", "small", "home upgrade", "home big upgrade"])
    t2 = sw.groupby("bucket", observed=True).agg(games=("miss", "size"), mean_miss=("miss", "mean"),
                                                 home_cover=("miss", lambda m: (m > 0).sum() / (m != 0).sum()))
    md += [t2.round(3).to_markdown(), ""]
    # betting rule at the close and at Tuesday: back the side whose QB situation improved
    def rule(frame, line_col, thr=0.10):
        f = frame[frame.swap.abs() >= thr]
        mm = (f.result - f[line_col]) * np.sign(f.swap)
        n, w = int((mm != 0).sum()), int((mm > 0).sum())
        return dict(bets=n, win_pct=w / max(n, 1), roi=(w * 100 / 110 - (n - w)) / max(n, 1),
                    p=stats.binomtest(w, n, .5238, alternative="greater").pvalue if n else np.nan)
    rows = [dict(line="closing", period="2006-26", **rule(sw, "spread_line")),
            dict(line="closing", period="2017-26", **rule(sw[sw.season > 2016], "spread_line"))]
    m2 = sw.merge(el, on="game_id")
    if len(m2):
        rows.append(dict(line="Tuesday (median)", period="2020-26", **rule(m2, "early_spread")))
        rows.append(dict(line="closing", period="2020-26 same games", **rule(m2, "spread_line")))
        r, p = stats.pearsonr(m2.swap, m2.spread_line - m2.early_spread)
        md.append(f"Tuesday→close move per +0.1 swap: {np.polyfit(m2.swap, m2.spread_line - m2.early_spread, 1)[0] * 0.1:+.2f} pts (r={r:+.3f}, p={p:.4f}, n={len(m2)})")
        md.append("")
    md += ["## Rule: back the side whose starting QB is the bigger upgrade (|swap| ≥ 0.10), −110",
           pd.DataFrame(rows).round(4).to_markdown(index=False), ""]
    (ROOT / "reports/qb.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    build()
    analyse()
