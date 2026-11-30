"""Surface-adjusted Elo for tennis (the standard strong public baseline).

Two ratings per player: overall and per-surface. Prediction uses a blend
    r = (1 - w) * overall + w * surface
K-factor shrinks with experience (FiveThirtyEight tennis style): K = k0 / (n + 5) ** 0.4.
Ratings update after every completed match (walkovers skipped), across ALL levels
(ITF -> Grand Slam) so lower-tier results inform players' ratings. The prediction for a
match uses only ratings before that match (no look-ahead).
"""
import numpy as np
import pandas as pd


def run(d, k0=250.0, w=0.5, shape=0.4, level_boost=None):
    """Return pre-match P(p1 wins) for every row of d (d sorted by date, match_id)."""
    over, surf, n_over, n_surf = {}, {}, {}, {}
    p = np.empty(len(d))
    exp_n = np.empty(len(d))
    p1s, p2s = d.p1_id.values, d.p2_id.values
    sfs = d.surface.values
    won = d.p1_won.values
    wo = d.walkover.values
    lvl = d.category.values
    for i in range(len(d)):
        a, b, s = p1s[i], p2s[i], sfs[i]
        ra, rb = over.get(a, 1500.0), over.get(b, 1500.0)
        sa, sb = surf.get((a, s), 1500.0), surf.get((b, s), 1500.0)
        da = (1 - w) * ra + w * sa
        db = (1 - w) * rb + w * sb
        pi = 1 / (1 + 10 ** ((db - da) / 400))
        p[i] = pi
        exp_n[i] = min(n_over.get(a, 0), n_over.get(b, 0))
        if wo[i] or np.isnan(won[i]):
            continue
        y = won[i]
        mult = level_boost.get(lvl[i], 1.0) if level_boost else 1.0
        for pl, opp_r, mine, key, nmap, rmap in ((a, None, None, a, n_over, over),):
            pass
        # overall
        pa_o = 1 / (1 + 10 ** ((rb - ra) / 400))
        ka = mult * k0 / (n_over.get(a, 0) + 5) ** shape
        kb = mult * k0 / (n_over.get(b, 0) + 5) ** shape
        over[a] = ra + ka * (y - pa_o)
        over[b] = rb - kb * (y - pa_o)
        n_over[a] = n_over.get(a, 0) + 1
        n_over[b] = n_over.get(b, 0) + 1
        # surface
        pa_s = 1 / (1 + 10 ** ((sb - sa) / 400))
        ka = mult * k0 / (n_surf.get((a, s), 0) + 5) ** shape
        kb = mult * k0 / (n_surf.get((b, s), 0) + 5) ** shape
        surf[(a, s)] = sa + ka * (y - pa_s)
        surf[(b, s)] = sb - kb * (y - pa_s)
        n_surf[(a, s)] = n_surf.get((a, s), 0) + 1
        n_surf[(b, s)] = n_surf.get((b, s), 0) + 1
    return p, exp_n
