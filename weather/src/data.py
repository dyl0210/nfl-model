"""Weather data for Kalshi daily high/low markets (all free, Iowa Environmental Mesonet archives).

  - NBM (National Blend of Models) station text forecasts, archived runs: txn = forecast max/min (F),
    xnd = the blend's own standard deviation for it.
  - GFS MOS (MAV) n_x max/min, as a second opinion.
  - NWS CLI daily climate reports = Kalshi's settlement source (high/low, whole F).
  python3 weather/src/data.py      -> weather/data/{nbs,mav,cli}.parquet
"""
import io
import json
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STATIONS = sorted({v[3:] for v in json.load(open(ROOT.parent / "eda/data/wx_stations.json")).values()})
START, END = "2026-09-20", "2026-12-03"


def get(u, as_json=False):
    for a in range(6):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "research-script"}), timeout=120).read()
            return json.loads(r) if as_json else r.decode()
        except Exception:
            time.sleep(5 * (a + 1))
    return {} if as_json else ""


def main():
    (ROOT / "data").mkdir(parents=True, exist_ok=True)
    nbs, mav, cli = [], [], []
    for s in STATIONS:
        icao = "K" + s
        for model, out in (("NBS", nbs), ("GFS", mav)):
            # one month at a time keeps responses small
            for a, b in (("2026-09-20", "2026-10-20"), ("2026-10-20", "2026-11-20"), ("2026-11-20", END)):
                t = get(f"https://mesonet.agron.iastate.edu/cgi-bin/request/mos.py?station={icao}&model={model}"
                        f"&sts={a}T00:00Z&ets={b}T00:00Z&format=csv")
                if t.startswith("runtime"):
                    d = pd.read_csv(io.StringIO(t))
                    keep = [c for c in ("runtime", "ftime", "txn", "xnd", "n_x", "tmp") if c in d.columns]
                    d = d[keep]
                    d = d[pd.to_datetime(d.runtime).dt.hour.isin([12, 18])]      # keep hourly temps too (midnight-midnight window)
                    out.append(d.assign(station=s))
                time.sleep(0.5)
        for yr in (2026,):
            j = get(f"https://mesonet.agron.iastate.edu/json/cli.py?station={icao}&year={yr}&fmt=json", as_json=True)
            for r in j.get("results", []):
                cli.append(dict(station=s, date=r["valid"], high=r["high"], low=r["low"], precip=r.get("precip")))
        print(s, sum(len(x) for x in nbs if x.station.iloc[0] == s), flush=True)
    pd.concat(nbs).to_parquet(ROOT / "data/nbs.parquet")
    pd.concat(mav).to_parquet(ROOT / "data/mav.parquet")
    c = pd.DataFrame(cli)
    c["precip"] = c.precip.astype(str).replace("T", "0.0001")      # trace kept distinct from zero
    for k in ("high", "low", "precip"):
        c[k] = pd.to_numeric(c[k], errors="coerce")
    c.to_parquet(ROOT / "data/cli.parquet")
    print("saved", len(c), "CLI days")


if __name__ == "__main__":
    main()
