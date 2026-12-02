"""IMF PortWatch daily chokepoint transits (public ArcGIS feed) -> politics/data/portwatch.parquet
  python3 politics/src/portwatch.py          (chokepoint6 = Strait of Hormuz, chokepoint1 = Suez Canal)
"""
import json
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
URL = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/query"


def pull(pid):
    rows, off = [], 0
    while True:
        q = urllib.parse.urlencode(dict(where=f"portid='{pid}'", outFields="*", orderByFields="date ASC", resultOffset=off,
                                        resultRecordCount=2000, f="json"))
        req = urllib.request.Request(f"{URL}?{q}", headers={"User-Agent": "Mozilla/5.0"})
        d = json.load(urllib.request.urlopen(req, timeout=60))
        f = [x["attributes"] for x in d.get("features", [])]
        rows += f; off += len(f)
        if not f or not d.get("exceededTransferLimit"):
            break
    return rows


def main():
    d = pd.DataFrame(pull("chokepoint6") + pull("chokepoint1"))
    d["date"] = pd.to_datetime(d.date, unit="ms") if d.date.dtype != object else pd.to_datetime(d.date)
    d.to_parquet(ROOT / "data/portwatch.parquet")
    print(d.groupby("portname").date.agg(["min", "max", "size"]))
    print(d[d.portid == "chokepoint6"].tail(70)[["date", "n_total", "n_tanker", "n_container", "n_dry_bulk"]].to_string())


if __name__ == "__main__":
    main()
