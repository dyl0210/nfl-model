"""NHL box scores -> player-game table (who dressed, TOI, position) for injury/lineup features.
Uses the game ids already in nhl/data/games.parquet. Raw cached in nhl/data/raw_box/.
  python3 nhl/src/fetch_box.py   -> nhl/data/player_games.parquet
"""
import gzip
import json
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw_box"
UA = {"User-Agent": "Mozilla/5.0"}


def get(url):
    for a in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except Exception:
            time.sleep(2 * (a + 1))
    return None


def toi(s):
    try:
        m, x = s.split(":"); return int(m) + int(x) / 60
    except Exception:
        return 0.0


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    games = pd.read_parquet(ROOT / "data/games.parquet")
    rows = []
    for i, gid in enumerate(games.game):
        f = RAW / f"{gid}.json.gz"
        if f.exists():
            b = json.loads(gzip.decompress(f.read_bytes()))
        else:
            b = get(f"https://api-web.nhle.com/v1/gamecenter/{gid}/boxscore")
            time.sleep(0.12)
            if not b:
                continue
            f.write_bytes(gzip.compress(json.dumps(b).encode()))
        pbs = b.get("playerByGameStats", {})
        for side in ("homeTeam", "awayTeam"):
            team = b.get(side, {}).get("abbrev")
            for grp in ("forwards", "defense", "goalies"):
                for p in pbs.get(side, {}).get(grp, []):
                    rows.append(dict(game=gid, team=team, player=p.get("playerId"), pos=grp,
                                     name=(p.get("name") or {}).get("default"), toi=toi(p.get("toi", "0:00")),
                                     goals=p.get("goals", 0), assists=p.get("assists", 0)))
        if i % 500 == 0:
            print(i, len(rows), flush=True)
    pd.DataFrame(rows).to_parquet(ROOT / "data/player_games.parquet")
    print("player-games", len(rows))


if __name__ == "__main__":
    main()
