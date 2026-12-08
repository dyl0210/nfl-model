"""Bond scanner: near-certain Kalshi contracts (95-99c) whose outcome is ALREADY decided by public data, settling soon.

Verified bonds (outcome locked, only settlement left):
  * NBA player props during / after games: if a player's live ESPN box score already meets the threshold
    (points, rebounds, assists, threes, steals, blocks, PRA), the over YES cannot lose -> buy YES; if the game is
    FINAL and he is under, the NO cannot lose -> buy NO.
  * NBA game winner / spread / total markets for FINAL games still trading.
Unverified candidates: any other open market in the watched series priced 95-99c on either side closing within
MAX_H hours -- listed for a human to check (rules + source), never called safe.

Read-only / paper: prints a table; never places orders. Profit shown assumes a resting order at the bid (no fee)
and also the taker price after the fee.
  python3 tools/bond_scanner.py            one scan
  python3 tools/bond_scanner.py watch 2    rescan every 2 minutes, print only new verified bonds
"""
import json
import math
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone

KAPI = "https://api.elections.kalshi.com/trade-api/v2"
UA = {"User-Agent": "Mozilla/5.0"}
MAX_H = 48
LO = 0.94
PROPS = {"KXNBAPTS": "pts", "KXNBAREB": "reb", "KXNBAAST": "ast", "KXNBA3PT": "tpm", "KXNBASTL": "stl",
         "KXNBABLK": "blk", "KXNBAPRA": "pra"}
GAME = ["KXNBAGAME", "KXNBASPREAD", "KXNBATOTAL"]
OTHER = ["KXNHLGAME", "KXNHLTOTAL", "KXNFLGAME", "KXNCAAMBGAME", "KXNCAAWBGAME", "KXMLBNEXTTEAM", "KXNEXTTEAMMLB"]


def j(url):
    for k in range(6):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except urllib.error.HTTPError as e:
            if e.code != 429:
                return {}
            time.sleep(2 * (k + 1))
        except Exception:
            time.sleep(2)
    return {}


def norm(n):
    n = unicodedata.normalize("NFKD", str(n)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", n))


def fee(p):
    return math.ceil(round(0.07 * p * (1 - p) * 100, 6)) / 100


def markets(series):
    out, cur = [], ""
    for _ in range(5):
        d = j(f"{KAPI}/markets?series_ticker={series}&status=open&limit=1000" + (f"&cursor={cur}" if cur else ""))
        out += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    return out


def nba_live():
    """{normalized player name: (stats dict, state, short game name)} for today's and yesterday's games."""
    from zoneinfo import ZoneInfo
    res = {}
    for off in (0, 1):
        dt = datetime.fromtimestamp(time.time() - off * 86400, ZoneInfo("America/New_York"))
        day, kday = dt.strftime("%Y%m%d"), dt.strftime("%y%b%d").upper()      # ESPN date, Kalshi event date
        for e in j(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={day}").get("events", []):
            st = e["status"]["type"]["state"]           # pre / in / post
            if st == "pre":
                continue
            s = j(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={e['id']}")
            pbp = {}
            for pl in s.get("plays", []):
                tx = pl.get("text", "")
                m1 = re.match(r"(.+?) blocks ", tx)
                if m1:
                    pbp.setdefault(norm(m1.group(1)), {"blk": 0, "stl": 0, "tpm": 0})["blk"] += 1
                m2 = re.search(r"\((.+?) steals\)", tx)
                if m2:
                    pbp.setdefault(norm(m2.group(1)), {"blk": 0, "stl": 0, "tpm": 0})["stl"] += 1
                m3 = re.match(r"(.+?) makes .*three point", tx)
                if m3:
                    pbp.setdefault(norm(m3.group(1)), {"blk": 0, "stl": 0, "tpm": 0})["tpm"] += 1
                m4 = re.match(r"(.+?) (?:defensive|offensive) rebound", tx)
                if m4 and "team" not in m4.group(1).lower():
                    pbp.setdefault(norm(m4.group(1)), {"blk": 0, "stl": 0, "tpm": 0}).setdefault("reb", 0)
                    pbp[norm(m4.group(1))]["reb"] += 1
                m5 = re.search(r"\((.+?) assists\)", tx)
                if m5:
                    pbp.setdefault(norm(m5.group(1)), {"blk": 0, "stl": 0, "tpm": 0}).setdefault("ast", 0)
                    pbp[norm(m5.group(1))]["ast"] += 1
            for team in s.get("boxscore", {}).get("players", []):
                for blk in team.get("statistics", []):
                    keys = blk.get("keys", [])
                    for a in blk.get("athletes", []):
                        v = dict(zip(keys, a.get("stats", [])))
                        if not v or v.get("minutes") in (None, "", "--"):
                            continue
                        num = lambda k: float(str(v.get(k, "0")).split("-")[0] or 0)
                        stats = dict(pts=num("points"), reb=num("rebounds"), ast=num("assists"), stl=num("steals"), blk=num("blocks"),
                                     tpm=float(str(v.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted", "0-0")).split("-")[0] or 0))
                        pc = pbp.get(norm(a["athlete"]["displayName"]), {"blk": 0, "stl": 0, "tpm": 0})
                        pc = {"reb": 0, "ast": 0, **pc}
                        # box score vs play-by-play: YES checks use the LOWER count, NO checks the HIGHER one (pbp text
                        # can miss a make, e.g. a three described without "three point" -> false FINAL-under NO)
                        for kk in ("blk", "stl", "tpm", "reb", "ast"):
                            stats[kk + "_hi"] = max(stats[kk], pc[kk])
                            stats[kk] = min(stats[kk], pc[kk])
                        stats["pra"] = stats["pts"] + stats["reb"] + stats["ast"]
                        stats["pra_hi"] = stats["pts"] + stats["reb_hi"] + stats["ast_hi"]
                        res[(kday, norm(a["athlete"]["displayName"]))] = (stats, st, e.get("shortName"))
    return res


SEEN = {}


NFL = {"KXNFLPASSCOMP": ("comp", 0), "KXNFLPASSYDS": ("pass", 5), "KXNFLRSHATT": ("ratt", 0), "KXNFLRSHYDS": ("rush", 10),
       "KXNFLREC": ("rec", 0), "KXNFLRECYDS": ("recyds", 10), "KXNFLANYTD": ("td", 0), "KXNFLPASSTDS": ("passtd", 0)}


def nfl_live():
    """{(event code date, name): (stats, state, game)} for NFL games today; yards need a buffer (can go down)."""
    from zoneinfo import ZoneInfo
    res = {}
    for e in j("https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard").get("events", []):
        st = e["status"]["type"]["state"]
        if st == "pre":
            continue
        kday = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York")).strftime("%y%b%d").upper()
        s = j(f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={e['id']}")
        acc = {}
        for team in s.get("boxscore", {}).get("players", []):
            for blk in team.get("statistics", []):
                keys = blk.get("keys", [])
                for a in blk.get("athletes", []):
                    v = dict(zip(keys, a.get("stats", [])))
                    d = acc.setdefault(norm(a["athlete"]["displayName"]), dict(comp=0, pass_=0, ratt=0, rush=0, rec=0, recyds=0, td=0, passtd=0))
                    d.setdefault("_pk", pkey(a["athlete"]["displayName"]))
                    f = lambda k: num(v.get(k, "0"))
                    if blk["name"] == "passing":
                        d["comp"] = f("completions/passingAttempts"); d["pass_"] = f("passingYards"); d["passtd"] = f("passingTouchdowns")
                    elif blk["name"] == "rushing":
                        d["ratt"] = f("rushingAttempts"); d["rush"] = f("rushingYards"); d["td"] += f("rushingTouchdowns")
                    elif blk["name"] == "receiving":
                        d["rec"] = f("receptions"); d["recyds"] = f("receivingYards"); d["td"] += f("receivingTouchdowns")
        # play-by-play cross-check for catches (Dec 7: ESPN box briefly logged a Javonte Williams RUN as a catch)
        pc = {}
        for dr in s.get("drives", {}).get("previous", []) + ([s["drives"]["current"]] if s.get("drives", {}).get("current") else []):
            for pl in dr.get("plays", []):
                tx = pl.get("text", "")
                if " pass " not in tx or re.search(r"incomplete|INTERCEPTED|No Play|TWO-POINT|REVERSED", tx):
                    continue
                mr = re.search(r" pass [^.]*?to ([A-Z][a-z]*)\.([A-Z][A-Za-z'\-]+)", tx)
                if not mr:
                    continue
                y = re.search(r"for (-?\d+) yards?|for no gain", tx[mr.end():])
                c = pc.setdefault((mr.group(1)[0].lower() + mr.group(2).lower()), [0, 0])
                c[0] += 1; c[1] += int(y.group(1)) if y and y.group(1) else 0
        for nm, d in acc.items():
            d["pass"] = d.pop("pass_")
            pk = d.pop("_pk")
            if d["rec"] or d["recyds"]:
                c = pc.get(pk, [0, 0])
                d["rec"] = min(d["rec"], c[0]); d["recyds"] = min(d["recyds"], c[1])
            res[(kday, nm)] = (d, st, e.get("shortName"))
    return res


def scan():
    now = time.time()
    live = nba_live()
    rows = []
    nlive = nfl_live()
    for series, (stat, buf) in NFL.items():
        for m in markets(series):
            sub = m.get("yes_sub_title") or ""
            if ":" not in sub:
                continue
            nm, line = sub.split(":", 1)
            mm = re.search(r"(\d+)\+", line)
            k = 1 if stat == "td" else (int(mm.group(1)) if mm else None)
            if k is None:
                continue
            kday = m["event_ticker"].split("-")[1][:7]
            p = nlive.get((kday, norm(nm)))
            if not p:
                continue
            stats, state, game = p
            yb, ya = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
            key = (m["ticker"], stats[stat] >= k + buf)
            stable = now - SEEN.setdefault(key, now) >= 60
            if stats[stat] >= k + buf and 0 < ya < 1 and stable:
                rows.append(dict(kind="VERIFIED", why=f"NFL {nm} has {stats[stat]:.0f} {stat} (needs {k}{', +' + str(buf) + ' buffer' if buf else ''}) [{state} {game}]",
                                 buy="YES", ask=ya, bid=yb, ticker=m["ticker"], close=m["close_time"]))
            elif state == "post" and stats[stat] < k and 0 < yb <= 0.15 and stable:
                rows.append(dict(kind="VERIFIED", why=f"NFL {nm} FINAL {stats[stat]:.0f} {stat} (needed {k}) [{game}]",
                                 buy="NO", ask=1 - yb, bid=1 - ya, ticker=m["ticker"], close=m["close_time"]))
    for series, stat in PROPS.items():
        for m in markets(series):
            sub = m.get("yes_sub_title") or ""
            if ":" not in sub:
                continue
            nm, line = sub.split(":", 1)
            try:
                k = int(line.strip().rstrip("+"))
            except ValueError:
                continue
            kday = m["event_ticker"].split("-")[1][:7]                 # e.g. 26DEC03 -- same game date only
            p = live.get((kday, norm(nm)))
            if not p:
                continue
            stats, state, game = p
            yb, ya = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
            key = (m["ticker"], stats[stat] >= k)
            first = SEEN.setdefault(key, now)
            stable = now - first >= (240 if state == "in" else 60)    # live stats get revised mid-game (Dec 4 SA@DAL)
            # reb/ast are judgement calls ESPN revises even after 4+ min (Ace Bailey 6->5 reb, Dec 6): live YES needs +1 cushion
            cush = 1 if state == "in" and stat in ("reb", "ast", "pra") else 0
            if stats[stat] >= k + cush and 0 < ya < 1 and stable:
                rows.append(dict(kind="VERIFIED", why=f"{nm} has {stats[stat]:.0f} {stat} (needs {k}) [{state} {game}]",
                                 buy="YES", ask=ya, bid=yb, ticker=m["ticker"], close=m["close_time"]))
            elif state == "post" and stats.get(stat + "_hi", stats[stat]) < k and 0 < yb <= 0.15 and stable:
                # yb <= 0.15: if anyone still bids YES >15c on a FINAL game, assume they see the official stat (ESPN missed a Clingan block Dec 5)
                rows.append(dict(kind="VERIFIED", why=f"{nm} FINAL {stats[stat]:.0f} {stat} (needed {k}) [{game}]",
                                 buy="NO", ask=1 - yb, bid=1 - ya, ticker=m["ticker"], close=m["close_time"]))
    for series in GAME + OTHER:
        for m in markets(series):
            try:
                hrs = (datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")).timestamp() - now) / 3600
            except Exception:
                continue
            if hrs > MAX_H:
                continue
            yb, ya = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
            for side, ask, bid in (("YES", ya, yb), ("NO", 1 - yb if yb else 0, 1 - ya if ya else 0)):
                if LO <= ask < 1:
                    rows.append(dict(kind="CHECK", why=f"{m.get('title', '')[:60]} | {m.get('yes_sub_title', '')} ({hrs:.0f}h to close)",
                                     buy=side, ask=round(ask, 2), bid=round(bid, 2), ticker=m["ticker"], close=m["close_time"]))
    for r in rows:
        r["profit_maker_at_bid"] = round(1 - r["bid"], 3) if 0 < r["bid"] < 1 else None
        r["profit_taker"] = round(1 - r["ask"] - fee(r["ask"]), 3) if 0 < r["ask"] < 1 else None
    rows = [r for r in rows if r["profit_taker"] is not None and (r["kind"] == "VERIFIED" or r["profit_taker"] >= 0)]
    return sorted(rows, key=lambda r: (r["kind"] != "VERIFIED", -(r["profit_taker"] or 0)))


def show(rows):
    if not rows:
        print("no bonds right now"); return
    for r in rows:
        print(f"{r['kind']:8s} buy {r['buy']:3s} ask {r['ask']:.2f} (taker +{r['profit_taker']:.2f}, resting at bid "
              f"+{r['profit_maker_at_bid'] or 0:.2f}) | {r['why']} | {r['ticker']}")


def pkey(name):
    """'Javonte Williams' -> 'jwilliams' (ESPN NFL play-by-play writes J.Williams / Ja.Williams)."""
    w = [x for x in re.sub(r"[^a-z' \-]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()).split()
         if x not in ("jr", "sr", "ii", "iii", "iv")]
    return (w[0][0] + w[-1]) if len(w) >= 2 else "".join(w)


def num(x):
    """ESPN box values like '12', '3/5', '--' (stat not yet populated) -> float; unparseable -> 0."""
    try:
        return float(str(x).split("/")[0] or 0)
    except ValueError:
        return 0.0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "watch":
        seen = set(); mins = float(sys.argv[2]) if len(sys.argv) > 2 else 2
        while True:
            try:
                rows = scan()
            except Exception as ex:          # one bad ESPN payload must not kill the watcher
                print("ERROR", repr(ex)[:200], flush=True); time.sleep(60 * mins); continue
            new = [r for r in rows if r["kind"] == "VERIFIED" and (r["ticker"], r["buy"]) not in seen]
            for r in new:
                seen.add((r["ticker"], r["buy"]))
            if new:
                print(datetime.now(timezone.utc).strftime("%H:%M"), flush=True); show(new)
            time.sleep(60 * mins)
    else:
        show(scan())
