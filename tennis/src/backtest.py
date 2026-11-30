"""Pre-registered protocol (written before looking at results):

  * 2021 = Elo warm-up only (ratings start at 1500 for everyone).
  * DEV  = 2022-2023: tune Elo (k0, surface weight w) on log-loss; fit the market blend;
           choose the betting threshold.
  * HOLD = 2024-2026: scored ONCE with the DEV choices.
  * Bets are placed at the OPENING Pinnacle price (what you could get early), graded on the
    winner (retirements count, walkovers void), and CLV is measured vs the closing line.

Models:
  elo          : surface Elo alone
  blend        : logistic regression on [logit(market_open), logit(elo)] fitted on DEV —
                 i.e. start from the opening line and let Elo nudge it.
Market baselines: opening and closing no-vig (proportional) and Shin-adjusted probabilities.
"""
import itertools
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression

import data
import elo

ROOT = Path(__file__).resolve().parents[1]


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def shin(o1, o2):
    """Shin's method: removes the margin accounting for favourite-longshot bias."""
    pi = np.vstack([1 / o1, 1 / o2]).T
    B = pi.sum(1)
    out = np.empty(len(B))
    for i, (row, b) in enumerate(zip(pi, B)):
        if not np.isfinite(b):
            out[i] = np.nan; continue
        lo, hi = 0.0, 0.4
        for _ in range(50):
            z = (lo + hi) / 2
            p = (np.sqrt(z ** 2 + 4 * (1 - z) * row ** 2 / b) - z) / (2 * (1 - z))
            lo, hi = (z, hi) if p.sum() > 1 else (lo, z)
        out[i] = p[0] / p.sum()
    return out


def prepare():
    d = data.load()
    d["year"] = d.date.dt.year
    return d


def tune(d):
    dev = (d.year.between(2022, 2023)) & d.o1_open.notna() & ~d.walkover & d.p1_won.notna()
    grid = []
    for k0, w in itertools.product([150, 250, 350], [0.3, 0.5, 0.7]):
        p, _ = elo.run(d, k0=k0, w=w)
        grid.append(dict(k0=k0, w=w, logloss=ll(p[dev], d.p1_won[dev])))
        print(grid[-1], flush=True)
    g = pd.DataFrame(grid).sort_values("logloss")
    return g


def main():
    d = prepare()
    g = tune(d)
    best = g.iloc[0]
    d["elo"], d["exp_n"] = elo.run(d, k0=best.k0, w=best.w)
    d.to_parquet(ROOT / "data/with_elo.parquet")
    g.to_csv(ROOT / "reports/elo_grid.csv", index=False)
    print("chosen", best.to_dict())


if __name__ == "__main__":
    main()
