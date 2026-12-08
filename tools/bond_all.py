"""Bonds + news-lag scanner for every person/event market on Kalshi (trades, next team, coach out / next coach,
signings, resignations, nominations ...), all sports and politics.

Two outputs:
  1. LAG  -- a fresh public transaction / headline names someone whose Kalshi market has NOT moved yet
             (near-certain side still < 90c). This is the real edge: news first, market later.
  2. BOND -- near-certain side priced 90-99c and the news feed confirms it (name + action word). Collect the
             last cents; settles when the move is made official.
News sources (free, public): ESPN transactions (NFL/NBA/NHL/MLB), MLB Stats API transactions, ESPN news
headlines (NFL, NBA, NHL, MLB, college football, men's/women's college basketball). Read-only / paper.
  python3 tools/bond_all.py              one sweep
  python3 tools/bond_all.py watch 5      every 5 min; prints only new LAG / BOND lines
  NTFY_TOPIC=your-topic python3 tools/bond_all.py watch 5    ... and pushes them to your phone (ntfy app)
"""
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

KAPI = "https://api.elections.kalshi.com/trade-api/v2"
UA = {"User-Agent": "Mozilla/5.0"}
SERIES_RX = re.compile(r"NEXTTEAM|COACHOUT|NEXTCOACH|NEWCOACH|COACHONDATE|TRADE|SIGN|LEAVE|FIRED|RESIGN|OUT$|NFLNEXTCOACHOUT|"
                       r"NEXTCOACHOUT|ADMINLEAVE|CABOUT|CABCHANGE|NOMIN|CONFIRM|RETIRE", re.I)
LEAGUES = {"nfl": "football/nfl", "nba": "basketball/nba", "nhl": "hockey/nhl", "mlb": "baseball/mlb"}
NEWS = ["football/nfl", "basketball/nba", "hockey/nhl", "baseball/mlb", "football/college-football",
        "basketball/mens-college-basketball", "basketball/womens-college-basketball"]
ACTION = re.compile(r"\b(fired|resign|stepping down|steps down|out as|parted ways|relieved of|hired|hire|named|agreed|"
                    r"signed|signs|sign|acquired|traded|trade|waived|released|retire|nominated|confirmed|leaving|departs)", re.I)


OUT_ACT = re.compile(r"\b(fired|fires|resign|resigns|stepping down|steps down|out as|parted ways|part ways|relieved of|leaving|"
                     r"leaves|departs|retire|retires|ousted|dismiss)", re.I)
HIRE_ACT = re.compile(r"\b(hire|hires|hired|named|finalizes|finalized|agreed|agrees|to become|tabbed|lands)", re.I)
TRADE_ACT = re.compile(r"\b(traded|acquired|acquire|deal sends|sends)\b", re.I)
MOVE_ACT = re.compile(r"\b(signed|signs|agreed to terms|agrees|acquired|traded|claimed|joins|finalizes)", re.I)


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


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", " ", s)


def news_items(days=4):
    cut = datetime.now(timezone.utc) - timedelta(days=days)
    out = []
    for lg, path in LEAGUES.items():
        for t in j(f"https://site.api.espn.com/apis/site/v2/sports/{path}/transactions?limit=300").get("transactions", []):
            try:
                if datetime.fromisoformat(t["date"].replace("Z", "+00:00")) >= cut:
                    out.append(dict(src=f"ESPN {lg} transactions", when=t["date"], text=f"{t.get('team', {}).get('displayName', '')}: {t.get('description', '')}"))
            except Exception:
                pass
    d0 = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    for t in j(f"https://statsapi.mlb.com/api/v1/transactions?startDate={d0}&endDate={datetime.now(timezone.utc):%Y-%m-%d}").get("transactions", []):
        if "minor league" not in (t.get("description") or "").lower():
            out.append(dict(src="MLB official", when=t.get("date"), text=t.get("description", "")))
    for path in NEWS:
        for a in j(f"https://site.api.espn.com/apis/site/v2/sports/{path}/news?limit=100").get("articles", []):
            try:
                if datetime.fromisoformat(a["published"].replace("Z", "+00:00")) >= cut:
                    out.append(dict(src=f"ESPN news {path.split('/')[-1]}", when=a["published"], text=a.get("headline", "") + " -- " + (a.get("description") or "")))
            except Exception:
                pass
    for x in out:
        x["n"] = norm(x["text"])
    return out


def person_markets():
    ss = j(f"{KAPI}/series?limit=50000").get("series", [])
    pick = [s["ticker"] for s in ss if SERIES_RX.search(s["ticker"])]
    rows = []
    for s in pick:
        cur = ""
        for _ in range(3):
            d = j(f"{KAPI}/events?series_ticker={s}&status=open&with_nested_markets=true&limit=200" + (f"&cursor={cur}" if cur else ""))
            for e in d.get("events", []):
                for m in e.get("markets", []):
                    yb, ya = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
                    rows.append(dict(series=s, event=e.get("title", ""), sub=m.get("yes_sub_title") or "", ticker=m["ticker"],
                                     yb=yb, ya=ya, vol=float(m.get("volume_fp") or 0), close=m.get("close_time", "")[:10],
                                     rules=(m.get("rules_primary") or "")[:160]))
            cur = d.get("cursor")
            if not cur or not d.get("events"):
                break
    return rows


GENERIC = re.compile(r"Pro |College|Next|Team|Coach|Football|Basketball|Baseball|Hockey|Retires|League|Before|Wins|Out|"
                     r"Players|Traded|Admin|Leave|Who|Will|Trump|Head|The ", re.I)
LEAGUE_OF = [("NFL", ("nfl", "football/nfl")), ("NBA", ("nba", "basketball/nba")), ("MLB", ("mlb", "baseball/mlb", "MLB official")),
             ("NHL", ("nhl", "hockey/nhl")), ("NCAAF", ("college-football",)), ("NCAAMB", ("mens-college-basketball",)),
             ("NCAAWB", ("womens-college-basketball",)), ("WNBA", ("wnba",))]


def league_ok(series, src):
    for tag, keys in LEAGUE_OF:
        if tag in series:
            return any(k in src for k in keys)
    return True                                    # politics etc.: any source


def person(row):
    """(person, outcome) -- 'X Next Team' events: person from the title, outcome = the YES team;
    list-style events (coaches out, players traded, admin leaving): person = the YES subtitle, outcome = YES itself."""
    title = row["event"]
    m = re.match(r"(.+?)(?:'s|’s)? [Nn]ext [Tt]eam", title)
    if m:
        return norm(m.group(1)).strip(), norm(row["sub"]).strip()
    sub = row["sub"]
    if re.match(r"^[A-Z][a-zA-Z'\.\-]+( [A-Z][a-zA-Z'\.\-]+){1,2}$", sub) and not GENERIC.search(sub):
        return norm(sub).strip(), None
    return None, None


def sweep():
    news = news_items(); mk = person_markets()
    lag, bond = [], []
    for r in mk:
        who, outcome = person(r)
        if not who or len(who.split()) < 2:
            continue
        kind = ("nextcoach" if re.search(r"NEXTCOACH|NEWCOACH", r["series"]) else
                "out" if re.search(r"COACHOUT|LEAVE|CABOUT|CABCHANGE|FIRED|RESIGN|OUT$", r["series"]) else
                "trade" if "TRADE" in r["series"] else "nextteam" if outcome is not None else "other")
        act = {"out": OUT_ACT, "nextcoach": HIRE_ACT, "trade": TRADE_ACT, "nextteam": MOVE_ACT}.get(kind, ACTION)
        team = None
        if kind == "nextcoach":
            mt = re.match(r"(.+?) (?:Football|Pro Basketball|Basketball|Pro Football|Pro Hockey|Pro Baseball)", r["event"])
            team = norm(mt.group(1)).strip() if mt else None
        hits = [x for x in news if league_ok(r["series"], x["src"]) and re.search(r"\b" + re.escape(who) + r"\b", x["n"])
                and act.search(x["text"]) and "interim" not in x["n"]
                # "Alabama fires OC Grubb ... DeBoer is staying" (Dec 7): coordinator moves / stay news are not the head coach out
                # rumor columns ("Shams' Inside Pass: NBA buzz on Anthony Davis ... trades", Dec 8) are not a trade
                and not (kind == "trade" and re.search(r"\b(buzz|rumou?rs?|inside pass|intel|could|would|might|interest|talks|monitoring|sources say)\b", x["n"]))
                and not (kind == "out" and re.search(r"\b(coordinator|assistant|staying|stays|remain|remains|committed|extension)\b", x["n"]))
                and (team is None or re.search(r"\b" + re.escape(team) + r"\b", x["n"]))]
        if not hits:
            continue
        h = sorted(hits, key=lambda x: x["when"] or "")[-1]
        line = dict(market=f"{r['event'][:45]} | {r['sub'][:30]}", yes=f"{r['yb']:.2f}/{r['ya']:.2f}", vol=round(r["vol"]),
                    close=r["close"], news=f"[{h['src']} {str(h['when'])[:16]}] {h['text'][:160]}", ticker=r["ticker"])
        if outcome is None:          # list-style: news about this person with an action word -> YES likely
            yes_side = True
        else:                         # next-team: the news item must name the YES team (full name, word-bounded)
            yes_side = bool(outcome) and outcome != "retires no team" and re.search(r"\b" + re.escape(outcome) + r"\b", h["n"]) is not None
            # "claimed X off waivers FROM Dallas" / "traded FROM Dallas": the named team is the OLD team, not the next one
            if yes_side and re.search(r"\b(from|by|released by|waived by)\s+(the\s+)?" + re.escape(outcome) + r"\b", h["n"]):
                yes_side = False
            # "New Orleans Pelicans: Acquired G Jalen Green from Phoenix for G Dejounte Murray" -> Murray LEAVES the
            # team in the "<Team>:" prefix (ESPN transactions format), so that team is not his next team
            pre, _, body = h["text"].partition(":")
            if yes_side and body and re.search(r"\b" + re.escape(outcome) + r"\b", norm(pre)) \
                    and re.search(r"\bfor\b.*\b" + re.escape(who) + r"\b", norm(body)):
                yes_side = False
        if yes_side and r["ya"] < 0.90:
            lag.append({**line, "signal": "news matches YES but YES still cheap -> READ the item, then buy YES if it is official"})
        elif yes_side and 0.90 <= r["ya"] < 1:
            bond.append({**line, "signal": f"BOND YES +{1 - r['ya']:.2f} before fee (settles when official)"})
    return lag, bond


def show(lag, bond):
    print(f"== LAG (news out, market not moved): {len(lag)}")
    for x in sorted(lag, key=lambda x: -x["vol"])[:25]:
        print(f"  {x['market']} YES {x['yes']} vol {x['vol']} close {x['close']}\n      {x['news']}\n      -> {x['signal']}  {x['ticker']}")
    print(f"== BOND (near-certain + news-confirmed): {len(bond)}")
    for x in sorted(bond, key=lambda x: -x["vol"])[:25]:
        print(f"  {x['market']} YES {x['yes']} vol {x['vol']} close {x['close']} -> {x['signal']}\n      {x['news']}")


def push(msg):
    """Phone push via ntfy.sh if NTFY_TOPIC is set (same setup as alerts/news_alerts.py)."""
    import os
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        return
    try:
        urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg[:3500].encode(),
                                                      headers={"Title": "Kalshi news-lag / bond"}), timeout=15)
    except Exception:
        pass


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "watch":
        seen = set(); mins = float(sys.argv[2]) if len(sys.argv) > 2 else 5
        while True:
            lag, bond = sweep()
            new = [x for x in lag + bond if x["ticker"] not in seen]
            for x in new:
                seen.add(x["ticker"])
            if new:
                print(datetime.now(timezone.utc).strftime("%H:%M"), flush=True)
                show([x for x in new if x in lag], [x for x in new if x in bond])
                push("\n\n".join(f"{x['market']} YES {x['yes']}\n{x['news']}\n{x['signal']}" for x in new))
            time.sleep(60 * mins)
    else:
        show(*sweep())
