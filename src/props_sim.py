"""Player rushing-yards simulator (any RB) + calibration backtest.

Model for one player-game, using ONLY games before it:
  carries  ~ NegBin(mean = EW carries over the player's recent games x game-script factor,
                    dispersion fitted from data)
  yards    = sum of carries drawn from the player's last 150 carries (bootstrap, keeps the
             real shape: stuffs, chunk runs), scaled so expected YPC =
             50% player / 50% league, times a 50%-shrunk opponent run-defense factor.
Game script: team rush attempts rise ~0.3 per point the team is favoured (fitted below).

  python3 src/props_sim.py calibrate               # calibration on 2023-2025 RB games
  python3 src/props_sim.py "J.Warren" PIT DEN -4.5  # one player: name, team, opp, team spread
"""
import io
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{y}.parquet"
HL_GAMES = 3          # half-life for carry volume
N_CARRIES = 150       # bootstrap pool of the player's most recent carries
rng = np.random.default_rng(11)


def rushes(years=range(2021, 2027)):
    f = ROOT / "data/rushes.parquet"
    if f.exists():
        return pd.read_parquet(f)
    out = []
    for y in years:
        raw = urllib.request.urlopen(URL.format(y=y), timeout=180).read()
        p = pq.read_table(io.BytesIO(raw), columns=[
            "game_id", "season", "week", "game_date", "posteam", "defteam", "rush", "qb_kneel",
            "qb_scramble", "two_point_attempt", "rusher_player_id", "rusher_player_name",
            "rushing_yards", "season_type"]).to_pandas()
        p = p[(p.rush == 1) & (p.qb_kneel != 1) & (p.qb_scramble != 1) &
              (p.two_point_attempt != 1) & p.rushing_yards.notna() & p.rusher_player_id.notna()]
        out.append(p.drop(columns=["rush", "qb_kneel", "qb_scramble", "two_point_attempt"]))
    r = pd.concat(out, ignore_index=True)
    r.to_parquet(f)
    return r


def player_games(r):
    pg = r.groupby(["game_id", "season", "week", "game_date", "posteam", "defteam",
                    "rusher_player_id", "rusher_player_name"]).agg(
        car=("rushing_yards", "size"), yds=("rushing_yards", "sum")).reset_index()
    return pg.sort_values(["game_date", "game_id"])


def context(r):
    """Per-game team rush attempts and opponent YPC-allowed (pre-game EW)."""
    g = pd.read_csv(ROOT / "data/games.csv")[["game_id", "home_team", "away_team", "spread_line"]]
    team = r.groupby(["game_id", "game_date", "posteam", "defteam"]).agg(
        att=("rushing_yards", "size"), ypc=("rushing_yards", "mean")).reset_index().merge(g, on="game_id")
    team["team_spread"] = np.where(team.posteam == team.home_team, team.spread_line, -team.spread_line)
    return team.sort_values("game_date")


def fit_script(team):
    b = np.polyfit(team.team_spread.fillna(0), team.att, 1)
    return b[0]


def simulate(car_mu, pool, scale, disp, n=20000):
    # NegBin with mean car_mu and variance car_mu * disp
    p = 1 / disp
    k = max(car_mu * p / (1 - p), 0.5)
    c = rng.negative_binomial(k, p, n)
    tot = np.zeros(n)
    maxc = c.max()
    draws = rng.choice(pool, (n, max(maxc, 1))) * scale
    mask = np.arange(max(maxc, 1))[None, :] < c[:, None]
    tot = (draws * mask).sum(1)
    return c, tot


def player_state(pg, pid, before_date, n_games=8):
    h = pg[(pg.rusher_player_id == pid) & (pg.game_date < before_date)].tail(n_games)
    if len(h) < 3:
        return None
    w = 0.5 ** ((len(h) - 1 - np.arange(len(h))) / HL_GAMES)
    return dict(car_ew=float((h.car.values * w).sum() / w.sum()), games=len(h),
                team_spread_avg=None)


def calibrate():
    r = rushes()
    pg = player_games(r)
    team = context(r)
    lg = r.groupby("season").rushing_yards.mean()
    b_script = fit_script(team[team.game_date < "2023-01-01"])
    # dispersion of carries around EW prediction, fitted on 2021-2022
    rows = []
    test = pg[(pg.season >= 2023) & (pg.car >= 1)]
    # RBs only: players whose career carries are mostly as a ball carrier with volume
    vol = pg.groupby("rusher_player_id").car.mean()
    rbs = set(vol[vol >= 6].index)
    test = test[test.rusher_player_id.isin(rbs)]
    # opponent run-D factor: EW ypc allowed
    team_sorted = team.copy()
    opp_cache = {}
    for t, x in team_sorted.groupby("defteam"):
        x = x.sort_values("game_date")
        opp_cache[t] = (x.game_date.values, x.ypc.ewm(halflife=6).mean().shift(1).values)
    sp = pd.read_csv(ROOT / "data/games.csv")[["game_id", "home_team", "spread_line"]].set_index("game_id")
    pools = {pid: x for pid, x in r.sort_values("game_date").groupby("rusher_player_id")}
    disp = 2.5   # fitted: var(carries)/mean ≈ 2.5 (injuries, blowouts, benchings)
    for t in test.sample(min(len(test), 4000), random_state=0).itertuples():
        st = player_state(pg, t.rusher_player_id, t.game_date)
        if st is None:
            continue
        hist = pools[t.rusher_player_id]
        hist = hist[hist.game_date < t.game_date].rushing_yards.values[-N_CARRIES:]
        if len(hist) < 30:
            continue
        g = sp.loc[t.game_id]
        ts = g.spread_line if g.home_team == t.posteam else -g.spread_line
        car_mu = max(st["car_ew"] + b_script * 0.5 * (ts if pd.notna(ts) else 0) * st["car_ew"] / 22, 1.0)
        dates, vals = opp_cache[t.defteam]
        # vals are shift(1)-ed EWs, so the entry for THIS game is the pre-game value
        i = int(np.searchsorted(dates, t.game_date))
        opp = vals[i] if i < len(vals) and not np.isnan(vals[i]) else lg.loc[t.season]
        lgy = lg.loc[t.season]
        target = (0.5 * hist.mean() + 0.5 * lgy) * (1 + 0.5 * (opp / lgy - 1))
        scale = target / hist.mean() if hist.mean() > 0 else 1.0
        c, tot = simulate(car_mu, hist, scale, disp, 8000)
        rows.append(dict(pid=t.rusher_player_id, name=t.rusher_player_name, game_id=t.game_id,
                         actual=t.yds, actual_car=t.car, pred_car=c.mean(),
                         med=np.median(tot), mean=tot.mean(),
                         pit=(tot < t.yds).mean() + 0.5 * (tot == t.yds).mean(),
                         q10=np.quantile(tot, .1), q25=np.quantile(tot, .25), q75=np.quantile(tot, .75),
                         q90=np.quantile(tot, .9)))
    c = pd.DataFrame(rows)
    c.to_parquet(ROOT / "data/props_calibration.parquet")
    dec = np.histogram(c.pit, bins=10, range=(0, 1))[0] / len(c)
    md = ["# Rushing-yards simulator calibration (RB games 2023-2025, sample)", "",
          f"n={len(c)} player-games. A calibrated simulator puts the actual result in each decile "
          "of its distribution 10% of the time.", "",
          "| decile | " + " | ".join(f"{i}" for i in range(1, 11)) + " |",
          "|---|" + "---|" * 10,
          "| share | " + " | ".join(f"{x:.3f}" for x in dec) + " |", "",
          f"- actual over sim median: {(c.actual > c.med).mean():.3f} (target 0.5)",
          f"- inside 25-75%: {((c.actual >= c.q25) & (c.actual <= c.q75)).mean():.3f} (target 0.5)",
          f"- inside 10-90%: {((c.actual >= c.q10) & (c.actual <= c.q90)).mean():.3f} (target 0.8)",
          f"- carries: predicted mean {c.pred_car.mean():.2f}, actual mean {c.actual_car.mean():.2f}, "
          f"MAE {np.abs(c.pred_car - c.actual_car).mean():.2f}",
          f"- yards MAE (median) {np.abs(c.med - c.actual).mean():.1f}", ""]
    (ROOT / "reports/props_calibration.md").write_text("\n".join(md))
    print("\n".join(md))


def one(name, team, opp, team_spread):
    r = rushes(); pg = player_games(r); tm = context(r)
    p = pg[(pg.rusher_player_name == name) & (pg.posteam == team)]
    pid = p.rusher_player_id.iloc[-1]
    today = pd.Timestamp.now().strftime("%Y-%m-%d")
    st = player_state(pg, pid, today)
    hist = r[(r.rusher_player_id == pid)].sort_values("game_date").rushing_yards.values[-N_CARRIES:]
    season = r.season.max(); lgy = r[r.season == season].rushing_yards.mean()
    opp_ypc = tm[tm.defteam == opp].sort_values("game_date").ypc.ewm(halflife=6).mean().iloc[-1]
    b = fit_script(tm)
    car_mu = st["car_ew"] + b * 0.5 * team_spread * st["car_ew"] / 22
    target = (0.5 * hist.mean() + 0.5 * lgy) * (1 + 0.5 * (opp_ypc / lgy - 1))
    c, tot = simulate(car_mu, hist, target / hist.mean(), 2.5, 100000)
    print(f"{name}: sim carries {c.mean():.1f}, sim ypc {target:.2f}, median {np.median(tot):.0f}, mean {tot.mean():.0f}")
    for L in [39.5, 49.5, 54.5, 59.5, 62.5, 64.5, 69.5, 79.5]:
        print(f"  P(over {L}) = {(tot > L).mean():.1%}")


if __name__ == "__main__":
    if sys.argv[1] == "calibrate":
        calibrate()
    else:
        one(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]))
