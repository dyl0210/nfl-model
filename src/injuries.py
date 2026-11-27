"""Pre-game injury features from the official NFL injury report (nflverse).

For each team-week: sum over listed players of
    P(player misses | report status) x player's recent snap share
grouped by position. Snap share comes only from games BEFORE that week
(merge_asof, strictly backward), so nothing from the game itself leaks in.
Coverage: 2013+ (snap counts start in 2013).

Output: data/injury_feats.parquet keyed by (season, week, team).
"""
import io
import re
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
B = "https://github.com/nflverse/nflverse-data/releases/download"
RELOCATED = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
MISS_PROB = {"Out": 1.0, "Doubtful": 0.8, "Questionable": 0.2}
GROUPS = {
    "qb": {"QB"},
    "ol": {"T", "G", "C", "OT", "OG", "OL"},
    "skill": {"WR", "TE", "RB", "FB"},
    "front": {"DE", "DT", "NT", "DL", "LB", "OLB", "ILB", "MLB", "EDGE"},
    "db": {"CB", "S", "FS", "SS", "DB"},
}
FIRST = 2013


def _get(kind, y):
    raw = urllib.request.urlopen(f"{B}/{kind}/{kind}_{y}.parquet", timeout=120).read()
    return pd.read_parquet(io.BytesIO(raw))


def norm(name):
    s = re.sub(r"[^a-z ]", "", str(name).lower())
    return re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", s).strip().replace(" ", "")


def build(last_year=2026):
    years = range(FIRST, last_year + 1)
    snaps = pd.concat([_get("snap_counts", y) for y in years], ignore_index=True)
    inj = pd.concat([_get("injuries", y) for y in years], ignore_index=True)

    snaps["team"] = snaps.team.replace(RELOCATED)
    snaps["key"] = snaps.player.map(norm)
    snaps["share"] = snaps[["offense_pct", "defense_pct"]].max(axis=1).fillna(0)
    snaps["t"] = (snaps.season * 100 + snaps.week).astype("int64")
    snaps = snaps.sort_values("t")
    # importance after each appearance = mean share over the last 4 appearances (incl. this one)
    snaps["imp"] = snaps.groupby(["team", "key"]).share.transform(lambda s: s.rolling(4, 1).mean())

    inj["team"] = inj.team.replace(RELOCATED)
    inj["key"] = inj.full_name.map(norm)
    inj["p_miss"] = inj.report_status.map(MISS_PROB).fillna(0.0)
    inj = inj[inj.p_miss > 0].copy()
    inj = inj[inj.week.notna()]
    inj["t"] = (inj.season * 100 + inj.week).astype("int64")
    inj = inj.sort_values("t")

    m = pd.merge_asof(inj, snaps[["t", "team", "key", "imp"]], on="t", by=["team", "key"],
                      direction="backward", allow_exact_matches=False)
    m["imp"] = m.imp.fillna(0.0)
    m["w"] = m.p_miss * m.imp
    for g, pos in GROUPS.items():
        m[f"inj_{g}"] = np.where(m.position.isin(pos), m.w, 0.0)
    cols = [f"inj_{g}" for g in GROUPS]
    out = m.groupby(["season", "week", "team"])[cols].sum().reset_index()
    out["inj_total"] = out[cols].sum(axis=1)
    out.to_parquet(DATA / "injury_feats.parquet")
    return out


if __name__ == "__main__":
    o = build()
    print(o.shape)
    print(o.describe().round(3).T)
    print(o.sort_values("inj_qb", ascending=False).head(8))
