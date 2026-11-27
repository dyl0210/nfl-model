"""Key-number-aware probabilities and Kalshi fee math.

NFL margins pile up on 3, 7, 10, 6, 14..., so a plain normal curve misprices spreads,
pushes and moneylines. We use a discrete distribution over integer outcomes:

    P(result = k | mu)  ∝  Normal(k; mu, sigma)  x  m_k

where m_k ("key-number multiplier") = how often margin k actually happened divided by how
often a normal curve centred on the closing line said it would (pooled over all games,
symmetrised so m_k = m_-k). Totals work the same way with their own multipliers.
Only games before `before_season` are used, so it's leak-free in backtests.
"""
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
SIG_M, SIG_T = 13.5, 13.3
K_M = np.arange(-70, 71)
K_T = np.arange(0, 131)


@lru_cache(maxsize=8)
def _mult(kind, before_season=9999):
    g = pd.read_csv(ROOT / "data/games.csv")
    g = g[(g.season >= 2006) & (g.season < before_season) & g.result.notna() & g.spread_line.notna()]
    if kind == "m":
        mu, y, K, sig = g.spread_line.values, g.result.values, K_M, SIG_M
    else:
        g = g[g.total_line.notna()]
        mu, y, K, sig = g.total_line.values, g.total.values, K_T, SIG_T
    pmf = norm.pdf((K[None, :] - mu[:, None]) / sig)
    pmf /= pmf.sum(1, keepdims=True)
    expected = pmf.sum(0)
    actual = np.array([(y == k).sum() for k in K], float)
    m = (actual + 1) / (expected + 1)                # +1 smoothing for rare outcomes
    if kind == "m":
        m = (m + m[::-1]) / 2                         # symmetric: home/away margins alike
        m[K == 0] = actual[K == 0] / max(expected[K == 0], 1e-9)   # ties are rare: keep raw
    return m


def _raw_pmf(c, K, sig, m):
    p = norm.pdf((K - c) / sig) * m
    return p / p.sum()


@lru_cache(maxsize=20000)
def _pmf_cached(mu, kind, before_season):
    """Reweighting by m_k shifts the distribution, so re-centre it: find the centre c whose
    reweighted pmf has its median at mu (P(>mu) + P(=mu)/2 = 0.5). That way, when the
    model's number equals the line, both sides are a coin flip, as they should be."""
    K, sig = (K_M, SIG_M) if kind == "m" else (K_T, SIG_T)
    m = _mult(kind, before_season)
    lo, hi = mu - 4, mu + 4
    for _ in range(40):
        c = (lo + hi) / 2
        p = _raw_pmf(c, K, sig, m)
        # continuity-corrected: each integer's mass spread over [k-0.5, k+0.5], so the
        # result moves smoothly with mu (−4.5 and −4.99 are no longer identical)
        above = (p * np.clip(K + 0.5 - mu, 0, 1)).sum()
        lo, hi = (c, hi) if above < 0.5 else (lo, c)
    return p


def _pmf(mu, kind, before_season):
    K = K_M if kind == "m" else K_T
    return K, _pmf_cached(round(float(mu), 3), kind, before_season)


def spread_probs(mu, line, before_season=9999):
    """P(home covers), P(push), P(away covers) for home spread `line` (nflverse sign:
    home covers if result > line), given model's expected home margin mu."""
    K, p = _pmf(mu, "m", before_season)
    return float(p[K > line].sum()), float(p[K == line].sum()), float(p[K < line].sum())


def home_win_prob(mu, before_season=9999):
    K, p = _pmf(mu, "m", before_season)
    return float(p[K > 0].sum() + p[K == 0].sum() / 2)


def total_probs(mu, line, before_season=9999):
    """P(over), P(push), P(under) given model's expected total mu."""
    K, p = _pmf(mu, "t", before_season)
    return float(p[K > line].sum()), float(p[K == line].sum()), float(p[K < line].sum())


# ---------------- Kalshi ----------------
def american_to_price(odds):
    """Kalshi contract price in dollars (pays $1) implied by American odds."""
    return 100 / (odds + 100) if odds > 0 else -odds / (-odds + 100)


def kalshi_fee(price, contracts=100):
    """Kalshi taker fee per contract: ceil(0.07 * C * P * (1-P)) to the cent, divided by C."""
    return np.ceil(0.07 * contracts * price * (1 - price) * 100) / 100 / contracts


def kalshi_ev(p_win, p_push, odds, contracts=100):
    """Expected profit per $1 risked buying at `odds` on Kalshi, after the taker fee.
    A push (spread/total landing exactly on the number) refunds the stake; the fee is not refunded."""
    price = american_to_price(odds)
    fee = kalshi_fee(price, contracts)
    cost = price + fee
    ev_per_contract = p_win * 1.0 + p_push * price - cost
    return ev_per_contract / cost, price, fee
