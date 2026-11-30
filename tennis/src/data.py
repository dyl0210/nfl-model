"""Load Valuebet Tennis match + Pinnacle odds data (CC BY 4.0, valuebetennis.com).

  python3 src/data.py refresh   # re-download all seasons (files are regenerated nightly)

Columns (translated from French): date, tournament, category (Main tour / Challenger / ITF ...),
gender (atp/wta), surface (hard/clay/grass/...), round, p1/p2 names+ids, opening & closing
decimal odds for p1/p2 (Pinnacle), winner id, score.
Each match appears once. Rows WITH odds are p1/p2 balanced (p1 wins 50.7% vs 50.9% implied); rows
WITHOUT odds are mostly winner-first, which is harmless for Elo (symmetric update) but means
nothing should be scored on rows without odds.
"""
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
URL = "https://www.valuebetennis.com/datasets/valuebetennis-matchs-{y}.csv"
SURF = {"dur": "hard", "hard": "hard", "terre battue": "clay", "terre": "clay", "gazon": "grass",
        "grass": "grass", "dur intérieur": "indoor", "moquette intérieur": "indoor", "moquette": "indoor"}
COLS = {"tournoi": "tournament", "tournoi_id": "tournament_id", "categorie": "category", "genre": "gender",
        "tour": "round", "joueur1": "p1", "joueur1_id": "p1_id", "joueur2": "p2", "joueur2_id": "p2_id",
        "cote1_ouverture": "o1_open", "cote2_ouverture": "o2_open", "cote1_cloture": "o1_close",
        "cote2_cloture": "o2_close", "vainqueur_id": "winner_id", "duree_min": "minutes"}


def refresh(years=range(2021, 2027)):
    for y in years:
        urllib.request.urlretrieve(URL.format(y=y), ROOT / f"data/vbt_{y}.csv")


def _unfinished(score):
    """True if the last set wasn't completed (retirement without a 'ret' marker)."""
    import re
    sets = re.findall(r"(\d+)-(\d+)", score)
    if not sets:
        return False
    a, b = map(int, sets[-1])
    hi, lo = max(a, b), min(a, b)
    return not ((hi == 6 and lo <= 4) or (hi == 7 and lo in (5, 6)) or (hi >= 6 and hi - lo == 2) or "(" in score.split()[-1])


def load():
    frames = []
    for f in sorted((ROOT / "data").glob("vbt_*.csv")):
        d = pd.read_csv(f, sep=None, engine="python", encoding="utf-8-sig")
        frames.append(d)
    d = pd.concat(frames, ignore_index=True).rename(columns=COLS)
    d["date"] = pd.to_datetime(d.date)
    d["surface"] = d.surface.map(SURF).fillna(d.surface)
    d = d.drop_duplicates("match_id").sort_values(["date", "match_id"]).reset_index(drop=True)
    d["played"] = d.winner_id.notna()
    d["p1_won"] = np.where(d.played, (d.winner_id == d.p1_id).astype(float), np.nan)
    # Walkovers (no match played) are void everywhere -> excluded. Retirements are KEPT and graded
    # on the player who advanced: that is how Kalshi settles tennis match markets.
    s = d.score.fillna("").str.lower().str.strip()
    # 'w/o' (2026 format), 'w.o', 'wo', 'walkover'. Empty scores are NOT walkovers: in 2021-25 they're
    # 18-30% of rows and many are real matches (audit). Only an explicit marker voids a match.
    d["walkover"] = s.str.contains(r"\bw\s*[/.]?\s*o\b|walkover|forfait", regex=True)
    # Only explicit markers: many scores are snapshots missing the last game ("6-3 5-2" = finished
    # 6-3 6-2), so an "unfinished-looking" last set is NOT evidence of a retirement.
    d["retired"] = s.str.contains(r"\bret|\babd?\b|\bdef\b", regex=True)
    # no-vig market probabilities (proportional method)
    for t in ("open", "close"):
        i1, i2 = 1 / d[f"o1_{t}"], 1 / d[f"o2_{t}"]
        d[f"mkt_{t}"] = i1 / (i1 + i2)
        d[f"margin_{t}"] = i1 + i2 - 1
    return d


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "refresh":
        refresh()
    d = load()
    print(d.shape)
    print(d.groupby(["gender", "category"]).size().unstack(0))
    print(d.surface.value_counts())
    print("with open+close odds:", (d.o1_open.notna() & d.o1_close.notna()).mean().round(3),
          "| walkover:", d.walkover.mean().round(4), "| retired:", d.retired.mean().round(3))
    print(d.date.min(), d.date.max())
