"""Low-noise betting news alerts. Only fires when news can move a market you care about.

An alert needs ONE of:
  A) a headline from ESPN's NFL/NBA/college news that mentions a WATCHLIST team/player AND a high-impact phrase
     (ruled out, out for season, torn, fired, traded, signs, released, suspended, named starter, ...)
  B) a Kalshi market on the watchlist moving >= MOVE_CENTS since the last check (news often shows here first)
Then: de-duplicated (never the same story twice), capped at MAX_PER_DAY, silent during QUIET hours (ET).

Delivery: prints alerts; if NTFY_TOPIC is set, also pushes to your phone via the free ntfy app
(install "ntfy" from the App Store, subscribe to a long random topic name, export NTFY_TOPIC=that-name).
  python3 alerts/news_alerts.py            # one check (run every 10-15 min via cron / Task Scheduler)
  python3 alerts/news_alerts.py --test     # send one test alert
Watchlist: alerts/watchlist.json (auto-adds teams/players from futures/positions.csv and wcbb/paper/real_orders.csv).
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
import sys; sys.path.insert(0, str(ROOT))
STATE = ROOT / "state.json"
API = "https://api.elections.kalshi.com/trade-api/v2"
FEEDS = {"NFL": "football/nfl", "NBA": "basketball/nba", "CFB": "football/college-football",
         "NCAAW": "basketball/womens-college-basketball", "NHL": "hockey/nhl"}
IMPACT = re.compile(r"\b(ruled out|out for (the )?season|season[- ]ending|torn|tears?|acl|achilles|fractur|surgery|"
                    r"placed on (injured reserve|ir)|to ir\b|out indefinitely|won't play|will not play|inactive|"
                    r"fired|dismissed|relieved of|steps down|resigns|retir|traded|trade for|acquire|signs?|signed|"
                    r"released|waived|claimed|suspend|benched|named (the )?starter|will start|to start at quarterback)",
                    re.I)
# a TEAM-only match needs one of these (QB/coach/season-level news); a watchlist PLAYER match needs only IMPACT
STRONG = re.compile(r"\b(quarterback|qb|head coach|coach|fired|out for (the )?season|season[- ]ending|acl|achilles|"
                    r"named (the )?starter|will start|benched|suspend)", re.I)
QB_OUT = re.compile(r"\b(qb|quarterback)\b.*\b(out|injur|ruled out|ir\b|season[- ]ending|benched|torn|fracture|concussion)|"
                    r"\b(out|injur|ruled out|season[- ]ending|benched|torn|fracture|concussion).*\b(qb|quarterback)\b", re.I)
CFG = json.load(open(ROOT / "watchlist.json"))


def get(url, as_json=True):
    for a in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "alerts"}), timeout=30).read()
            return json.loads(r) if as_json else r
        except Exception:
            time.sleep(2 * (a + 1))
    return {} if as_json else b""


def load_state():
    s = json.loads(STATE.read_text()) if STATE.exists() else {}
    today = str(dt.date.today())
    if s.get("day") != today:
        s.update(day=today, sent_today=0)
    s.setdefault("seen", []); s.setdefault("prices", {})
    return s


def watch_terms():
    terms = set(CFG.get("teams", [])) | set(CFG.get("players", []))
    root = ROOT.parent
    for f, col in ((root / "futures/positions.csv", "market"), (root / "wcbb/paper/real_orders.csv", "team")):
        if f.exists():
            for line in f.read_text().splitlines()[1:]:
                parts = line.split(",")
                txt = parts[1] if len(parts) > 1 else ""
                for name, aliases in CFG.get("aliases", {}).items():
                    if name.lower() in txt.lower():
                        terms |= set(aliases)
    return {t for t in terms if t}


def headlines():
    out = []
    for lg, path in FEEDS.items():
        if lg not in CFG.get("leagues", FEEDS):
            continue
        j = get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/news?limit=50")
        for a in j.get("articles", []):
            out.append(dict(league=lg, headline=a.get("headline", ""), desc=a.get("description", ""),
                            link=(a.get("links", {}).get("web", {}) or {}).get("href", ""), published=a.get("published", "")))
    return out


def market_moves(state):
    alerts = []
    for tk in CFG.get("kalshi_tickers", []):
        m = get(f"{API}/markets/{tk}").get("market", {})
        if not m:
            continue
        b, a = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
        mid = (a + b) / 2 if a and b else None
        prev = state["prices"].get(tk)
        if mid is not None:
            if prev is not None and abs(mid - prev) * 100 >= CFG.get("MOVE_CENTS", 8):
                alerts.append(f"KALSHI MOVE {m.get('title', tk)[:70]}: {prev * 100:.0f}c -> {mid * 100:.0f}c. Check news.")
            state["prices"][tk] = mid
    return alerts


def push(msg):
    print(msg, flush=True)
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        try:
            urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg.encode(),
                                                          headers={"Title": "Betting alert", "Priority": "high"}), timeout=20)
        except Exception as e:
            print("ntfy failed:", e)


def quiet_now():
    et = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5)))       # ET (standard time)
    a, b = CFG.get("QUIET_ET", [1, 8])
    return a <= et.hour < b


def main(test=False):
    if test:
        push("Test alert: betting alerts are set up."); return
    s = load_state()
    terms = watch_terms()
    players = set(CFG.get("players", [])) | {t for t in terms if " " in t}
    teams = terms - players
    rx = lambda ts: re.compile(r"\b(" + "|".join(re.escape(t) for t in sorted(ts, key=len, reverse=True)) + r")\b", re.I) if ts else None
    ppat, tpat = rx(players), rx(teams)
    found = []
    for h in headlines():
        text = f"{h['headline']} {h['desc']}"
        hit_player = ppat is not None and ppat.search(h["headline"]) and IMPACT.search(text)
        hit_team = tpat is not None and tpat.search(h["headline"]) and IMPACT.search(text) and STRONG.search(text)
        if hit_player or hit_team:
            key = hashlib.md5(h["headline"].lower().encode()).hexdigest()
            if key not in s["seen"]:
                s["seen"].append(key)
                found.append(f"[{h['league']}] {h['headline'][:150]}")
    # QB-out headlines for ANY NFL team -> re-simulate that team's season and compare to Kalshi's ladder
    try:
        from qb_reprice import NICK, reprice
        for h in headlines():
            if h["league"] != "NFL" or not QB_OUT.search(f"{h['headline']} {h['desc']}"):
                continue
            key = "qb:" + hashlib.md5(h["headline"].lower().encode()).hexdigest()
            if key in s["seen"]:
                continue
            s["seen"].append(key)
            for nick, code in NICK.items():
                if re.search(rf"\b{nick}\b", h["headline"]):
                    edges, _, _ = reprice(code)
                    # record the QB downgrade so every season sim uses it (edit/remove futures/qb_overrides.json by hand)
                    of = ROOT.parent / "futures/qb_overrides.json"
                    ov = json.loads(of.read_text()) if of.exists() else {}
                    ov.setdefault(code, {"delta": -3.0, "note": f"auto: {h['headline'][:80]}"})
                    of.write_text(json.dumps(ov, indent=1))
                    for e in edges:
                        found.append(f"QB NEWS: {h['headline'][:80]} -> {e}")
    except Exception as e:
        print("qb reprice failed:", e)
    found += market_moves(s)
    s["seen"] = s["seen"][-2000:]
    for msg in found:
        if quiet_now() or s["sent_today"] >= CFG.get("MAX_PER_DAY", 6):
            print("suppressed:", msg); continue
        push(msg); s["sent_today"] += 1
    STATE.write_text(json.dumps(s))
    if not found:
        print("no alerts")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--test", action="store_true")
    main(ap.parse_args().test)
