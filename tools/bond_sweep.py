"""One-off sweep of EVERY open Kalshi event for near-certain contracts closing soon (bond candidates).
Lists the near-certain side priced 90-98c (ask) that closes within MAX_H hours, with volume, so a human can
check the rules + public source. Read-only.  python3 tools/bond_sweep.py [max_hours=72]
"""
import sys, time
from datetime import datetime, timezone
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from bond_all import j, KAPI
from bond_scanner import fee

def main(max_h=72):
    now = time.time(); rows = []; cur = ""; n = 0
    for _ in range(600):
        d = j(f"{KAPI}/events?status=open&with_nested_markets=true&limit=200" + (f"&cursor={cur}" if cur else ""))
        evs = d.get("events", [])
        for e in evs:
            n += 1
            for m in e.get("markets", []):
                try:
                    hrs = (datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")).timestamp() - now) / 3600
                except Exception:
                    continue
                if not (0 < hrs <= max_h):
                    continue
                yb, ya = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
                vol = float(m.get("volume_fp") or 0)
                for side, ask in (("YES", ya), ("NO", 1 - yb if yb > 0 else 0)):
                    if 0.90 <= ask <= 0.98:
                        prof = 1 - ask - fee(ask)
                        if prof >= 0.01:
                            rows.append((prof, side, ask, round(hrs, 1), round(vol), e.get("category", ""), e.get("title", "")[:70],
                                         (m.get("yes_sub_title") or "")[:40], m["ticker"]))
        cur = d.get("cursor")
        if not cur or not evs:
            break
    print(f"scanned {n} open events; {len(rows)} near-certain sides closing within {max_h}h")
    rows.sort(key=lambda r: (-r[0], r[3]))
    for r in rows:
        print(f"+{r[0]:.2f} {r[1]:3s} @{r[2]:.2f} {r[3]:5.1f}h vol {r[4]:>7} [{r[5]}] {r[6]} | {r[7]} | {r[8]}")

if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 72)
