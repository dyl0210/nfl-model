"""Long-history surface Elo from Jeff Sackmann's ATP/WTA match archive (2000-2026, mirror;
CC BY-NC-SA 4.0 — credit Jeff Sackmann / Tennis Abstract, non-commercial use).

Leak control: Sackmann dates matches by tournament START only, so for a Valuebet match we use
each player's rating after their last match in a tournament that started BEFORE the Valuebet
tournament's first recorded day. (In-tournament form is therefore ignored — conservative.)

Output: data/long_elo.parquet with match_id, lelo (P(p1 wins)), ln1, ln2 (career matches).
"""
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

import data

ROOT = Path(__file__).resolve().parents[1]
RORDER = {"Q1": 0, "Q2": 1, "Q3": 2, "Q4": 3, "R128": 4, "R64": 5, "R32": 6, "R16": 7, "QF": 8,
          "SF": 9, "F": 10, "RR": 8, "BR": 9, "ER": 3}
SURF = {"Hard": "hard", "Clay": "clay", "Grass": "grass", "Carpet": "indoor"}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


def load_sack():
    fr = []
    for f in sorted((ROOT / "data/sackmann").glob("*.csv")):
        x = pd.read_csv(f, usecols=["tourney_date", "surface", "winner_name", "loser_name", "round",
                                    "match_num", "tourney_id", "score"], low_memory=False)
        x["tour"] = "atp" if f.name.startswith("atp") else "wta"
        fr.append(x)
    s = pd.concat(fr, ignore_index=True).dropna(subset=["winner_name", "loser_name", "tourney_date"])
    s = s[~s.score.fillna("").str.contains("W/O|w/o|Walkover", regex=True)]
    s["date"] = pd.to_datetime(s.tourney_date.astype(int).astype(str), format="%Y%m%d")
    s["r"] = s["round"].map(RORDER).fillna(5)
    s["surface"] = s.surface.map(SURF).fillna("hard")
    s["w"], s["l"] = s.tour + ":" + s.winner_name.map(norm), s.tour + ":" + s.loser_name.map(norm)
    return s.sort_values(["date", "tourney_id", "r", "match_num"]).reset_index(drop=True)


def build(k0=250.0, w=0.3, shape=0.4):
    s = load_sack()
    over, surf, n = {}, {}, {}
    hist = {}                       # player -> list of (date, overall, {surface: rating}, n)
    for dt, sf, a, b in zip(s.date.values, s.surface.values, s.w.values, s.l.values):
        ra, rb = over.get(a, 1500.0), over.get(b, 1500.0)
        sa, sb = surf.get((a, sf), 1500.0), surf.get((b, sf), 1500.0)
        for (x, rx, ry, sx, sy, sign) in ((a, ra, rb, sa, sb, 1), (b, rb, ra, sb, sa, -1)):
            pass
        pa = 1 / (1 + 10 ** ((rb - ra) / 400)); ps = 1 / (1 + 10 ** ((sb - sa) / 400))
        ka, kb = k0 / (n.get(a, 0) + 5) ** shape, k0 / (n.get(b, 0) + 5) ** shape
        over[a] = ra + ka * (1 - pa); over[b] = rb - kb * (1 - pa)
        surf[(a, sf)] = sa + ka * (1 - ps); surf[(b, sf)] = sb - kb * (1 - ps)
        n[a] = n.get(a, 0) + 1; n[b] = n.get(b, 0) + 1
        for x in (a, b):
            hist.setdefault(x, []).append((dt, over[x], {k[1]: v for k, v in ()}, n[x]))
            # store surface ratings lazily: snapshot only the 4 surfaces for this player
            hist[x][-1] = (dt, over[x], {q: surf.get((x, q), 1500.0) for q in ("hard", "clay", "grass", "indoor")}, n[x])
    return hist


def lookup(hist, player, before, surface, w=0.3):
    h = hist.get(player)
    if not h:
        return 1500.0, 0
    dates = np.array([t[0] for t in h])
    i = np.searchsorted(dates, np.datetime64(before), side="left") - 1
    if i < 0:
        return 1500.0, 0
    _, o, sd, n = h[i]
    return (1 - w) * o + w * sd.get(surface, 1500.0), n


def main():
    hist = build()
    d = data.load()
    # Sackmann dates an event by its Monday; Valuebet's first recorded day can be up to ~3 days later,
    # so "before the Valuebet start" could include the event itself (audit: 2.8% leaked rows).
    # Use ratings from events dated at least 4 days before the Valuebet start.
    start = d.groupby("tournament_id").date.transform("min").dt.normalize() - pd.Timedelta(days=4)
    out = []
    cache = {}
    for mid, g, p1, p2, sf, st in zip(d.match_id, d.gender, d.p1, d.p2, d.surface, start):
        k1, k2 = f"{g}:{norm(p1)}", f"{g}:{norm(p2)}"
        r1, n1 = lookup(hist, k1, st, sf); r2, n2 = lookup(hist, k2, st, sf)
        out.append((mid, 1 / (1 + 10 ** ((r2 - r1) / 400)), n1, n2))
    o = pd.DataFrame(out, columns=["match_id", "lelo", "ln1", "ln2"])
    o.to_parquet(ROOT / "data/long_elo.parquet")
    print("matched both players (n>0):", ((o.ln1 > 0) & (o.ln2 > 0)).mean().round(3))


if __name__ == "__main__":
    main()
