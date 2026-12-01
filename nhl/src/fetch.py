"""NHL play-by-play -> shots table + games table (public api-web.nhle.com; no market data).

Seasons 2023-24 .. 2026-27 (regular season, game ids {season}02NNNN). Raw JSON cached gzipped in nhl/data/raw/.
Outputs:
  nhl/data/shots.parquet  one row per shot attempt (goal / shot-on-goal / missed / blocked) with location, type,
                          strength state, goalie in net, empty net, rebound & rush flags, score state
  nhl/data/games.parquet  one row per game: date, teams, final & regulation scores, OT/SO, starting goalies,
                          power-play opportunities
  python3 nhl/src/fetch.py
"""
import gzip
import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
SEASONS = [20232024, 20242025, 20252026, 20262027]
UA = {"User-Agent": "Mozilla/5.0"}
SHOT = {"goal", "shot-on-goal", "missed-shot", "blocked-shot"}


def get(url):
    for a in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 * (a + 1))
        except Exception:
            time.sleep(2 * (a + 1))
    return None


def secs(t):
    m, s = t.split(":")
    return int(m) * 60 + int(s)


def parse(p):
    gid, home, away = p["id"], p["homeTeam"]["id"], p["awayTeam"]["id"]
    ha = {home: p["homeTeam"]["abbrev"], away: p["awayTeam"]["abbrev"]}
    shots, prev = [], None
    hs = as_ = 0
    starters = {}
    pp = {home: 0, away: 0}
    for e in p["plays"]:
        k = e["typeDescKey"]; d = e.get("details", {}) or {}
        per = e["periodDescriptor"]["number"]; ptype = e["periodDescriptor"].get("periodType", "REG")
        if ptype == "SO":
            continue
        tsec = (per - 1) * 1200 + secs(e["timeInPeriod"])
        if k == "penalty" and d.get("duration", 0) in (2, 4, 5) and d.get("typeCode") != "MIS":
            drawn_by = home if d.get("eventOwnerTeamId") == away else away
            pp[drawn_by] += 1
        if k in SHOT:
            team = d.get("eventOwnerTeamId")
            if team is None:
                prev = (k, tsec, None, d.get("xCoord"), d.get("zoneCode")); continue
            if d.get("goalieInNetId") and team in (home, away):
                opp = away if team == home else home
                starters.setdefault(opp, d["goalieInNetId"])
            x, y = d.get("xCoord"), d.get("yCoord")
            sc = e.get("situationCode", "1551")
            ag, ask, hsk, hg = int(sc[0]), int(sc[1]), int(sc[2]), int(sc[3])
            is_home = team == home
            own_sk, opp_sk = (hsk, ask) if is_home else (ask, hsk)
            opp_goalie = ag if is_home else hg           # goalie of the defending team in net?
            if x is not None and y is not None:
                ax = abs(x)
                dist = math.hypot(89 - ax, y)
                ang = math.degrees(math.atan2(abs(y), max(89 - ax, 0.1)))
            else:
                dist = ang = float("nan")
            reb = prev is not None and prev[0] in SHOT and prev[2] == team and tsec - prev[1] <= 3
            rush = prev is not None and prev[4] in ("D", "N") and tsec - prev[1] <= 4 and prev[2] != team
            goal = k == "goal"
            diff = (hs - as_) if is_home else (as_ - hs)
            shots.append(dict(game=gid, team=ha.get(team), opp=ha.get(away if is_home else home), is_home=is_home,
                              period=per, t=tsec, kind=k, goal=goal, dist=dist, angle=ang, shot_type=d.get("shotType"),
                              own_sk=own_sk, opp_sk=opp_sk, empty_net=opp_goalie == 0, rebound=reb, rush=rush,
                              score_diff=diff, goalie=d.get("goalieInNetId"), shooter=d.get("shootingPlayerId")))
            if goal:
                if is_home: hs += 1
                else: as_ += 1
        prev = (k, tsec, d.get("eventOwnerTeamId"), d.get("xCoord"), d.get("zoneCode"))
    fin_h, fin_a = p["homeTeam"].get("score"), p["awayTeam"].get("score")
    last = p.get("gameOutcome", {}).get("lastPeriodType", "REG")
    reg_h = sum(1 for s in shots if s["goal"] and s["is_home"] and s["period"] <= 3)
    reg_a = sum(1 for s in shots if s["goal"] and not s["is_home"] and s["period"] <= 3)
    game = dict(game=gid, season=p["season"], date=p["gameDate"], start=p.get("startTimeUTC"), home=ha[home], away=ha[away],
                home_goals=fin_h, away_goals=fin_a, reg_home=reg_h, reg_away=reg_a, last_period=last,
                home_goalie=starters.get(home), away_goalie=starters.get(away), home_pp=pp[home], away_pp=pp[away])
    return shots, game


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    all_shots, games = [], []
    for season in SEASONS:
        misses = 0
        for n in range(1, 1400):
            gid = int(f"{str(season)[:4]}02{n:04d}")
            f = RAW / f"{gid}.json.gz"
            if f.exists():
                p = json.loads(gzip.decompress(f.read_bytes()))
            else:
                p = get(f"https://api-web.nhle.com/v1/gamecenter/{gid}/play-by-play")
                time.sleep(0.12)
                if p is None:
                    misses += 1
                    if misses > 15:
                        break
                    continue
                if p.get("gameState") not in ("OFF", "FINAL"):
                    continue                      # future / live games: not cached, re-fetched next run
                f.write_bytes(gzip.compress(json.dumps(p).encode()))
            if p.get("gameState") not in ("OFF", "FINAL"):
                continue
            misses = 0
            s, g = parse(p)
            all_shots += s; games.append(g)
            if n % 200 == 0:
                print(season, n, len(games), flush=True)
    pd.DataFrame(all_shots).to_parquet(ROOT / "data/shots.parquet")
    pd.DataFrame(games).to_parquet(ROOT / "data/games.parquet")
    print("games", len(games), "shots", len(all_shots))


if __name__ == "__main__":
    main()
