"""NBA steals resting-order bot for Kalshi (KXNBASTL). PAPER MODE BY DEFAULT.

Strategy (backtested in nba/reports/stocks_v2.md): rest a NO bid (= offer YES) on player steals ladders where the
v2 model says the over is overpriced. Backtest assumed every bid filled; this bot exists to find out how often
they really fill and whether fills are adversely selected (e.g. right before injury news).

  Paper (default): computes orders, logs them, and checks Kalshi's PUBLIC trade tape for trades that would have
                   filled each order. Touches no account.
    python3 nba/bot/steals_bot.py run --hours 3
  Live (your machine, your keys, explicit flags):
    export KALSHI_API_KEY_ID=...            # from kalshi.com -> Settings -> API keys
    export KALSHI_PRIVATE_KEY_PATH=~/kalshi_private_key.pem
    python3 nba/bot/steals_bot.py check                        # read-only: balance, open orders, positions
    python3 nba/bot/steals_bot.py run --hours 3 --live --i-understand-real-money
  Emergency stop: create the file nba/bot/STOP (the bot cancels everything it posted and exits),
                  or run:  python3 nba/bot/steals_bot.py cancel-all --live --i-understand-real-money

Safety limits live in nba/bot/config.json. The bot only ever BUYS NO with post-only limit orders (never crosses the
spread, never sells, never market orders), only on KXNBASTL, only inside the pre-game window, and cancels all of its
orders CANCEL_BEFORE_TIP_MIN minutes before each tip.
"""
import argparse
import base64
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parent / "src"))
import stocks_v2  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
BOT = Path(__file__).resolve().parent
CFG = json.load(open(BOT / "config.json"))
LOG = BOT / "logs"; LOG.mkdir(exist_ok=True)
STOP = BOT / "STOP"
TAG = "stlbot"


# ------------------------------------------------------------------ Kalshi client
class Kalshi:
    def __init__(self, live):
        self.live = live
        if live:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding
            self._h, self._p = hashes, padding
            self.key_id = os.environ["KALSHI_API_KEY_ID"]
            with open(os.path.expanduser(os.environ["KALSHI_PRIVATE_KEY_PATH"]), "rb") as f:
                self.pk = serialization.load_pem_private_key(f.read(), password=None)

    def _headers(self, method, path):
        ts = str(int(time.time() * 1000))
        msg = (ts + method + "/trade-api/v2" + path.split("?")[0]).encode()
        sig = self.pk.sign(msg, self._p.PSS(mgf=self._p.MGF1(self._h.SHA256()), salt_length=self._p.PSS.DIGEST_LENGTH),
                           self._h.SHA256())
        return {"KALSHI-ACCESS-KEY": self.key_id, "KALSHI-ACCESS-TIMESTAMP": ts,
                "KALSHI-ACCESS-SIGNATURE": base64.b64encode(sig).decode(), "Content-Type": "application/json"}

    def req(self, method, path, body=None, auth=False):
        for a in range(6):
            try:
                h = self._headers(method, path) if auth else {"Content-Type": "application/json"}
                r = urllib.request.Request(API + path, method=method, headers=h,
                                           data=json.dumps(body).encode() if body is not None else None)
                with urllib.request.urlopen(r, timeout=30) as resp:
                    t = resp.read()
                    return json.loads(t) if t else {}
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(1.5 * (a + 1)); continue
                raise RuntimeError(f"{method} {path} -> {e.code}: {e.read()[:300]!r}")
            except urllib.error.URLError:
                time.sleep(2 * (a + 1))
        raise RuntimeError(f"{method} {path} failed after retries")

    # public
    def market(self, ticker):
        return self.req("GET", f"/markets/{ticker}")["market"]

    def trades(self, ticker, min_ts):
        return self.req("GET", f"/markets/trades?ticker={ticker}&min_ts={int(min_ts)}&limit=1000").get("trades", [])

    # private (live only)
    def balance(self):
        return self.req("GET", "/portfolio/balance", auth=True)

    def open_orders(self):
        return self.req("GET", "/portfolio/orders?status=resting&limit=1000", auth=True).get("orders", [])

    def positions(self):
        return self.req("GET", "/portfolio/positions?limit=1000", auth=True)

    def fills(self, min_ts):
        return self.req("GET", f"/portfolio/fills?min_ts={int(min_ts)}&limit=1000", auth=True).get("fills", [])

    def place_no(self, ticker, count, no_cents, expiration_ts):
        body = dict(ticker=ticker, action="buy", side="no", type="limit", count=int(count), no_price=int(no_cents),
                    client_order_id=f"{TAG}-{uuid.uuid4().hex[:16]}", expiration_ts=int(expiration_ts), post_only=True)
        return self.req("POST", "/portfolio/orders", body, auth=True).get("order", {})

    def cancel(self, order_id):
        return self.req("DELETE", f"/portfolio/orders/{order_id}", auth=True)


# ------------------------------------------------------------------ helpers
def log(kind, **kw):
    f = LOG / f"{kind}_{dt.date.today():%Y%m%d}.csv"
    row = pd.DataFrame([dict(time=pd.Timestamp.now(tz="UTC"), **kw)])
    row.to_csv(f, mode="a", header=not f.exists(), index=False)


def refresh_data():
    """Box scores/schedule must include last night's games before projecting tonight."""
    import subprocess
    for cmd in (["python3", str(ROOT / "src/data.py"), "schedule"], ["python3", str(ROOT / "src/boxscores.py")]):
        subprocess.run(cmd, check=True, capture_output=True)


def size_factors():
    """Stake multiplier per player from how much we know: sample size and minutes stability.
    games: <20 games scales down linearly (floor 0.4). minutes CV (last 10 played games): stable roles get full size,
    volatile minutes (bench roles, returning from injury) get 0.7 / 0.5. Uncertain projections -> smaller bets."""
    box = pd.read_parquet(ROOT / "data/box.parquet")
    box = box[(~box.dnp) & (box["min"] > 0)].sort_values("date")
    out = {}
    for pl, g in box.groupby("player"):
        last = g["min"].tail(10)
        cv = last.std() / last.mean() if len(last) >= 3 and last.mean() > 0 else 1.0
        f_games = float(np.clip(len(g) / 20, 0.4, 1.0))
        f_cv = 1.0 if cv < 0.20 else (0.7 if cv < 0.35 else 0.5)
        out[stocks_v2.nname(pl)] = round(f_games * f_cv, 2)
    return out


def targets(board, now, sizes=None):
    """Orders the bot wants right now: {ticker: (no_cents, count, info)}."""
    c = CFG
    sizes = sizes or {}
    b = board[(board.stat == "stl")].copy()
    b["tip"] = pd.to_datetime(b.tip, utc=True)
    mins = (b.tip - now).dt.total_seconds() / 60
    b = b[(mins <= c["POST_WINDOW_MIN"]) & (mins >= c["CANCEL_BEFORE_TIP_MIN"])]
    b = b[(b.games >= c["MIN_GAMES"]) & (b.proj_min >= c["MIN_PROJ_MIN"]) & (b.spread <= c["MAX_SPREAD"])]
    out = {}
    for r in b.itertuples():
        fair_no = 1 - r.model
        # rest at (1 - ask) [= offer YES at the ask, as in the backtest], but never above fair_no - MIN_EDGE
        no_px = min(1 - r.ask, fair_no - c["MIN_EDGE"])
        no_c = int(np.floor(no_px * 100 + 1e-9))
        edge = fair_no - no_c / 100 - 0.0175 * (no_c / 100) * (1 - no_c / 100)
        if no_c < c["MIN_NO_CENTS"] or no_c > c["MAX_NO_CENTS"] or edge < c["MIN_EDGE"] or edge > c["MAX_EDGE"]:
            continue                           # MAX_EDGE: huge 'edges' are usually news the model can't see
        mult = sizes.get(stocks_v2.nname(r.market.split(":")[0]), 0.5)
        count = int(c["MAX_DOLLARS_PER_ORDER"] * mult // (no_c / 100))
        if count >= 1:
            out[r.ticker] = (no_c, count, dict(market=r.market, model=r.model, bid=r.bid, ask=r.ask, edge=round(edge, 3),
                                               tip=r.tip.isoformat(), proj_min=r.proj_min, size_mult=mult))
    return out


def run(hours, live):
    k = Kalshi(live)
    if live and not os.environ.get("KALSHI_API_KEY_ID"):
        sys.exit("set KALSHI_API_KEY_ID and KALSHI_PRIVATE_KEY_PATH first")
    mode = "LIVE" if live else "PAPER"
    print(f"[{mode}] steals bot, limits: {json.dumps(CFG)}", flush=True)
    refresh_data()
    sizes = size_factors()
    end = time.time() + hours * 3600
    mine = {}            # ticker -> dict(order_id, no_c, count, posted_ts, info)
    spent_today = 0.0
    last_board = 0
    board = None
    while time.time() < end:
        if STOP.exists():
            print("STOP file found -> cancelling everything", flush=True)
            break
        now = pd.Timestamp.now(tz="UTC")
        if board is None or time.time() - last_board > CFG["REFRESH_SEC"]:
            try:
                board = stocks_v2.live(quiet=True); last_board = time.time()
            except Exception as e:
                print("board failed:", e, flush=True); time.sleep(60); continue
        want = targets(board, now, sizes)
        # cancel orders no longer wanted or whose price changed
        for tk in list(mine):
            o = mine[tk]
            tip = pd.Timestamp(o["info"]["tip"])
            stale = tk not in want or want[tk][0] != o["no_c"] or (tip - now).total_seconds() / 60 < CFG["CANCEL_BEFORE_TIP_MIN"]
            if stale:
                if live and o.get("order_id"):
                    try:
                        k.cancel(o["order_id"])
                    except Exception as e:
                        print("cancel failed", tk, e, flush=True)
                log("actions", mode=mode, action="cancel", ticker=tk, no_cents=o["no_c"], count=o["count"])
                mine.pop(tk)
        # place new orders within limits
        open_dollars = sum(o["no_c"] / 100 * o["count"] for o in mine.values())
        for tk, (no_c, count, info) in want.items():
            if tk in mine:
                continue
            cost = no_c / 100 * count
            if len(mine) >= CFG["MAX_OPEN_ORDERS"] or open_dollars + cost > CFG["MAX_OPEN_DOLLARS"] \
                    or spent_today + cost > CFG["MAX_DOLLARS_PER_DAY"]:
                continue
            oid = None
            if live:
                try:
                    exp = int(pd.Timestamp(info["tip"]).timestamp()) - CFG["CANCEL_BEFORE_TIP_MIN"] * 60
                    oid = k.place_no(tk, count, no_c, exp).get("order_id")
                except Exception as e:
                    print("place failed", tk, e, flush=True); continue
            mine[tk] = dict(order_id=oid, no_c=no_c, count=count, posted_ts=time.time(), info=info)
            open_dollars += cost
            spent_today += cost          # conservative: counts posted dollars, not just filled
            log("actions", mode=mode, action="post", ticker=tk, no_cents=no_c, count=count, **info)
            print(f"[{mode}] post NO {count} @ {no_c}c  {info['market']}  model {info['model']:.3f} edge {info['edge']:+.3f}", flush=True)
        time.sleep(CFG["LOOP_SEC"])
    # shutdown: cancel everything this run posted
    for tk, o in mine.items():
        if live and o.get("order_id"):
            try:
                k.cancel(o["order_id"])
            except Exception as e:
                print("cancel failed", tk, e, flush=True)
        log("actions", mode=mode, action="cancel_shutdown", ticker=tk, no_cents=o["no_c"], count=o["count"])
    print(f"[{mode}] done", flush=True)


def paper_fills(day=None):
    """For each paper order: did a public trade happen at YES >= (100 - no_c) while it rested? (= we would be filled,
    given queue priority is uncertain this is an upper bound). Then grade by the market result."""
    k = Kalshi(False)
    f = LOG / f"actions_{day or f'{dt.date.today():%Y%m%d}'}.csv"
    a = pd.read_csv(f)
    a = a[a["mode"] == "PAPER"]
    posts = a[a.action == "post"]
    ends = a[a.action.str.startswith("cancel")].groupby("ticker").time.max()
    rows = []
    for r in posts.itertuples():
        t0 = pd.Timestamp(r.time).timestamp()
        t1 = pd.Timestamp(ends.get(r.ticker, pd.Timestamp.now(tz="UTC"))).timestamp()
        tr = [t for t in k.trades(r.ticker, t0) if t0 <= pd.Timestamp(t["created_time"]).timestamp() <= t1]
        # a YES buyer at >= our implied YES offer price hits us
        yes_offer = (100 - r.no_cents) / 100
        hit = [t for t in tr if float(t.get("yes_price_dollars") or t.get("yes_price", 0) / 100) >= yes_offer - 1e-9
               and t.get("taker_side") == "yes"]
        filled = min(r.count, int(sum(float(t.get("count_fp") or t.get("count") or 0) for t in hit)))
        m = k.market(r.ticker)
        res = m.get("result")
        pnl = None
        if filled and res in ("yes", "no"):
            p = r.no_cents / 100
            pnl = filled * ((1.0 if res == "no" else 0.0) - p - 0.0175 * p * (1 - p))
        rows.append(dict(ticker=r.ticker, market=r.market, no_cents=r.no_cents, count=r.count, model=r.model,
                         would_fill=filled, result=res, pnl=pnl))
        time.sleep(0.2)
    d = pd.DataFrame(rows)
    d.to_csv(LOG / f"paper_fills_{day or f'{dt.date.today():%Y%m%d}'}.csv", index=False)
    s = d[d.pnl.notna()]
    print(d.to_string(index=False))
    if len(s):
        cost = (s.would_fill * s.no_cents / 100).sum()
        print(f"\nfilled orders {len(s)}/{len(d)}, contracts {int(s.would_fill.sum())}, P&L ${s.pnl.sum():+.2f} on ${cost:.2f} "
              f"({s.pnl.sum() / cost:+.1%})")


def check():
    k = Kalshi(True)
    print("balance:", k.balance())
    print("resting orders:", len(k.open_orders()))
    print("bot orders:", [o["ticker"] for o in k.open_orders() if str(o.get("client_order_id", "")).startswith(TAG)])


def cancel_all():
    k = Kalshi(True)
    n = 0
    for o in k.open_orders():
        if str(o.get("client_order_id", "")).startswith(TAG):
            k.cancel(o["order_id"]); n += 1
    print("cancelled", n, "bot orders")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "paper-fills", "check", "cancel-all"])
    ap.add_argument("--hours", type=float, default=3)
    ap.add_argument("--day")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--i-understand-real-money", action="store_true")
    a = ap.parse_args()
    live = a.live and a.i_understand_real_money
    if a.live and not live:
        sys.exit("--live also needs --i-understand-real-money")
    if a.cmd in ("check", "cancel-all") and not live:
        sys.exit(f"{a.cmd} needs --live --i-understand-real-money (it reads your account)")
    {"run": lambda: run(a.hours, live), "paper-fills": lambda: paper_fills(a.day), "check": check,
     "cancel-all": cancel_all}[a.cmd]()
