"""Calibrate the win-total season sim on past seasons (2015-2025), leak-free.

For each season: freeze at week CUT (ratings from closing spreads of weeks <= CUT, next week's closing lines used as
"anchors" like Kalshi game prices), simulate the remaining regular season, and score P(final wins >= n) for every
team and n in [wins_now+1 .. wins_now+left] against the actual final wins (log loss, and calibration by band).
Grid over game noise SIG and season-level rating shock SHOCK; report the best and the current setting.
  python3 futures/calibrate_wins.py <nflverse games.csv>
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).parent))
import win_totals as wt  # noqa: E402

CUT, NSIM = 12, 4000


def season_rows(s, sig, shk, rng):
    s = s.copy()
    done = s[s.week <= CUT]
    rem = s[s.week > CUT]
    hist = s.copy()
    hist.loc[hist.week > CUT + 1, "spread_line"] = np.nan          # only lines known at the cut
    hist.loc[hist.week > CUT, "result"] = np.nan
    r, hfa, _ = wt.ratings(hist)
    teams = sorted(r); ix = {t: i for i, t in enumerate(teams)}
    wins = np.zeros(len(teams))
    for x in done.itertuples():
        if x.result > 0: wins[ix[x.home_team]] += 1
        elif x.result < 0: wins[ix[x.away_team]] += 1
        else: wins[ix[x.home_team]] += .5; wins[ix[x.away_team]] += .5
    W = np.tile(wins, (NSIM, 1))
    shock = rng.normal(0, shk, (NSIM, len(teams)))
    for x in rem.itertuples():
        h, a = ix[x.home_team], ix[x.away_team]
        if x.week == CUT + 1 and pd.notna(x.spread_line):
            mu = x.spread_line + shock[:, h] * 0                              # next week's line already known
        else:
            mu = (0 if x.location == "Neutral" else hfa) + r[x.home_team] - r[x.away_team] + shock[:, h] - shock[:, a]
        hw = rng.random(NSIM) < norm.cdf(mu / sig)
        W[:, h] += hw; W[:, a] += ~hw
    final = {t: 0.0 for t in teams}
    for x in s.itertuples():
        if x.result > 0: final[x.home_team] += 1
        elif x.result < 0: final[x.away_team] += 1
        else: final[x.home_team] += .5; final[x.away_team] += .5
    left = {t: int(((rem.home_team == t) | (rem.away_team == t)).sum()) for t in teams}
    rows = []
    for t in teams:
        i = ix[t]
        for n in np.arange(np.floor(wins[i]) + 1, wins[i] + left[t] + 0.5):
            p = float(np.clip((W[:, i] >= n).mean(), 0.005, 0.995))     # every rung kept: same set for all settings
            rows.append(dict(p=p, y=float(final[t] >= n)))
    return rows


def main(path):
    g = pd.read_csv(path, low_memory=False)
    g = g[(g.game_type == "REG") & g.season.between(2015, 2025) & g.result.notna()]
    out = []
    for sig in (13.0, 14.0):
        for shk in (0.0, 1.0, 2.0, 3.0, 4.0):
            rng = np.random.default_rng(0)
            rows = []
            for yr, s in g.groupby("season"):
                rows += season_rows(s, sig, shk, rng)
            d = pd.DataFrame(rows)
            ll = -np.mean(d.y * np.log(d.p) + (1 - d.y) * np.log(1 - d.p))
            d["band"] = pd.cut(d.p, [0, .1, .25, .5, .75, .9, 1])
            cal = d.groupby("band", observed=True).agg(p=("p", "mean"), hit=("y", "mean"), n=("y", "size"))
            out.append(dict(sig=sig, shock=shk, logloss=round(ll, 4), n=len(d),
                            tails=f"p<10%: {cal.iloc[0].p:.3f}->{cal.iloc[0].hit:.3f}; p>90%: {cal.iloc[-1].p:.3f}->{cal.iloc[-1].hit:.3f}"))
            print(out[-1], flush=True)
    o = pd.DataFrame(out).sort_values("logloss")
    Path(Path(__file__).parent / "calibration_wins.md").write_text(
        "# Win-total sim calibration, 2015-2025 (frozen at week 12)\n\n" + o.to_markdown(index=False))
    print(o.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1])
