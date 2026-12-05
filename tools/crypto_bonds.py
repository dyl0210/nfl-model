"""Verified crypto bonds: Kalshi hourly BTC/ETH/SOL/XRP/DOGE price markets about to settle, priced from live spot.

Settlement: CF Benchmarks real-time index, 60-second average before the hour (Kalshi rules). Spot = Coinbase.
P(side) = one-sided normal on log-distance to the strike, with sd = 1.5 x max(1-min realised vol over the last
2h, last 5h) x sqrt(minutes left)  (the 1.5 is a fat-tail safety margin). Only flags a side when
  P >= 0.985, cushion >= 3 safety-sd, ask 0.80-0.97, edge after taker fee >= 3c, someone is offering size.
Read-only. Prints one line per NEW or improved bond.
  python3 tools/crypto_bonds.py            one pass
  python3 tools/crypto_bonds.py watch 90   every 90 s
"""
import json
import math
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import numpy as np
from scipy.stats import norm

KAPI = "https://api.elections.kalshi.com/trade-api/v2"
COINS = {"BTC": ("KXBTCD", "KXBTC"), "ETH": ("KXETHD", "KXETH"), "SOL": ("KXSOLD", "KXSOLE"),
         "XRP": ("KXXRPD", "KXXRP"), "DOGE": ("KXDOGED", "KXDOGE")}
SAFETY, PMIN, ZMIN, EDGE = 1.5, 0.985, 3.0, 0.03


def j(url):
    for k in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))
        except urllib.error.HTTPError as e:
            if e.code != 429:
                return {}
            time.sleep(2 * (k + 1))
        except Exception:
            time.sleep(2)
    return {}


def fee(p):
    return math.ceil(round(0.07 * p * (1 - p) * 100, 6)) / 100


def spot_vol(coin):
    # exchange ticker = last trade (the v2 "spot" endpoint lagged ~1% during the Dec 5 flash crash)
    s = j(f"https://api.exchange.coinbase.com/products/{coin}-USD/ticker")
    c = j(f"https://api.exchange.coinbase.com/products/{coin}-USD/candles?granularity=60")
    if not s or not c or "price" not in s:
        return None, None
    closes = np.array([x[4] for x in sorted(c)], float)        # oldest -> newest
    S = float(s["price"])
    r = np.diff(np.log(np.append(closes, S)))
    vol = max(np.std(r[-15:]), np.std(r[-120:]), np.std(r[-300:]))
    # a >2% move in the last 15 min = crash/squeeze regime: snap-backs are fat-tailed -> no bonds
    if abs(math.log(S / closes[-15])) > 0.02:
        vol *= 3
    return S, float(vol)


def scan(max_min=65):
    now = datetime.now(timezone.utc); out = []
    for coin, series in COINS.items():
        S, v = spot_vol(coin)
        if not S:
            continue
        for ser in series:
            d = j(f"{KAPI}/events?series_ticker={ser}&status=open&with_nested_markets=true&limit=50")
            for e in d.get("events", []):
                for m in e.get("markets", []):
                    try:
                        mins = (datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")) - now).total_seconds() / 60
                    except Exception:
                        continue
                    if not (1 <= mins <= max_min):
                        continue
                    sd = SAFETY * v * math.sqrt(mins)
                    st, fl, cp = m.get("strike_type"), m.get("floor_strike"), m.get("cap_strike")
                    if st in ("greater", "greater_or_equal") and fl is not None:
                        z = math.log(S / float(fl)) / sd; p_yes = norm.cdf(z); zabs = abs(z)
                    elif st == "between" and fl is not None and cp is not None:
                        p_yes = norm.cdf(math.log(float(cp) / S) / sd) - norm.cdf(math.log(float(fl) / S) / sd)
                        zabs = min(abs(math.log(S / float(fl))), abs(math.log(S / float(cp)))) / sd
                        if float(fl) <= S <= float(cp):
                            zabs = 0
                    else:
                        continue
                    ya, yb = float(m.get("yes_ask_dollars") or 0), float(m.get("yes_bid_dollars") or 0)
                    for side, p, ask, size in (("YES", p_yes, ya, m.get("yes_ask_size_fp")), ("NO", 1 - p_yes, round(1 - yb, 2) if yb > 0 else 0, m.get("yes_bid_size_fp"))):
                        if p >= PMIN and zabs >= ZMIN and 0.80 <= ask <= 0.97 and p - ask - fee(ask) >= EDGE and float(size or 0) >= 1:
                            out.append(dict(ticker=m["ticker"], coin=coin, side=side, ask=ask, p=p, edge=p - ask - fee(ask), mins=mins,
                                            spot=S, sub=m.get("yes_sub_title") or "", size=float(size or 0), z=zabs))
    return out


def line(b):
    return (f"BOND {b['coin']} {b['side']} @{b['ask']:.2f} | {b['sub']} | spot {b['spot']:,.4g} | {b['mins']:.0f} min left | "
            f"P~{b['p']:.3f} ({b['z']:.1f} safety-sd) edge +{b['edge']:.2f} | size {b['size']:.0f} | {b['ticker']}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "watch":
        every = float(sys.argv[2]) if len(sys.argv) > 2 else 90
        best = {}
        while True:
            try:
                for b in scan():
                    k = (b["ticker"], b["side"])
                    if k not in best or b["ask"] < best[k] - 0.005:
                        best[k] = b["ask"]; print(datetime.now(timezone.utc).strftime("%H:%M"), line(b), flush=True)
            except Exception as ex:
                print("ERROR", repr(ex)[:200], flush=True)
            time.sleep(every)
    else:
        bs = scan()
        print(f"{len(bs)} verified crypto bonds") if bs else print("no verified crypto bonds right now")
        for b in sorted(bs, key=lambda b: -b["edge"]):
            print(line(b))
