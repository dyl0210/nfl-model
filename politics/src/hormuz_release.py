"""Tuesday release race logger (paper, read-only). PortWatch publishes the previous Mon-Sun daily counts on Tuesday
morning UTC; KXHORMUZWEEKLY / KXHORMUZPEAK / KXSUEZWEEKLY close at 13:00-14:00 UTC the same day. This polls the
public ArcGIS feed every POLL seconds, records the exact moment the new week appears, computes the settled values,
and snapshots every Kalshi rung's bid/ask each poll -> shows how long stale prices survive after the data is public.
  python3 politics/src/hormuz_release.py [hours=5] -> politics/paper/release_<date>.csv + .log
"""
import datetime as dt
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "eda/src"))
from fetch import API, get  # noqa: E402

URL = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/query"
POLL = 15
SERIES = {"KXHORMUZWEEKLY": ("chokepoint6", "sum"), "KXHORMUZPEAK": ("chokepoint6", "max"), "KXSUEZWEEKLY": ("chokepoint1", "sum"),
          "KXPANAMAWEEKLY": ("chokepoint2", "sum"), "KXBABELMANDEBWEEKLY": ("chokepoint4", "sum")}


def latest(pid, n=10):
    q = urllib.parse.urlencode(dict(where=f"portid='{pid}'", outFields="date,n_total", orderByFields="date DESC",
                                    resultRecordCount=n, f="json"))
    req = urllib.request.Request(f"{URL}?{q}", headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    out = []
    for x in d.get("features", []):
        a = x["attributes"]; v = a["date"]
        day = dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc).date() if isinstance(v, (int, float)) else dt.date.fromisoformat(v[:10])
        out.append((day, a["n_total"]))
    return sorted(out)


def main(hours=5.0):
    out = ROOT / "paper"; out.mkdir(exist_ok=True)
    tag = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
    f = open(out / f"release_{tag}.csv", "a"); lg = open(out / f"release_{tag}.log", "a")
    say = lambda s: (print(s, flush=True), lg.write(s + "\n"), lg.flush())
    if f.tell() == 0:
        f.write("ts,series,ticker,bid,ask,data_max_date\n")
    base = {pid: latest(pid)[-1][0] for pid, _ in SERIES.values()}
    say(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} start; latest data dates {base}")
    seen = {}
    end = time.time() + hours * 3600
    while time.time() < end:
        now = dt.datetime.now(dt.timezone.utc)
        for pid in base:
            try:
                rows = latest(pid)
            except Exception as e:
                say(f"{now:%H:%M:%S} feed error {pid} {e}"); continue
            if rows and rows[-1][0] > base[pid] and pid not in seen:
                seen[pid] = now
                wk_end = rows[-1][0]; wk = [v for d, v in rows if (wk_end - d).days < 7]
                say(f"{now:%H:%M:%S} NEW DATA {pid} through {wk_end}: daily {wk} sum {sum(wk)} max {max(wk)}")
        for s, (pid, how) in SERIES.items():
            for m in get(f"{API}/markets?series_ticker={s}&status=open&limit=100").get("markets", []):
                f.write(f"{now:%H:%M:%S},{s},{m['ticker']},{m.get('yes_bid_dollars')},{m.get('yes_ask_dollars')},{base[pid] if pid not in seen else 'NEW'}\n")
        f.flush()
        time.sleep(POLL)
    say("done")


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 5.0)
