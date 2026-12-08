# Tuesday chokepoint release race — Dec 8, 2026 (paper, read-only)

Logger: `politics/src/hormuz_release.py 5.5`, 09:00–14:30 UTC, polled Kalshi quotes + IMF PortWatch
(ArcGIS `Daily_Chokepoints_Data`) every 15 s. Raw data: `politics/paper/release_20261208.{csv,log}`.
Markets: week ending Sun Dec 6; all close 15:00 UTC Dec 8.

## Result: no edge — the market repriced before our feed saw the data

| Series | Actual | Our feed saw new data | Market fully repriced (last winning-side ask ≤ 95¢) |
|---|---|---|---|
| KXPANAMAWEEKLY (sum) | 195 | 13:21:28 | 13:18:09 |
| KXHORMUZWEEKLY (sum) | 19 | 13:50:48 | 13:17:54 |
| KXHORMUZPEAK (max) | 7 | 13:50:48 | 13:18:27 |
| KXSUEZWEEKLY (sum) | 333 | 14:09:38 | 13:18:09 |
| KXBABELMANDEBWEEKLY (sum) | 210 | 14:14:32 | 13:18:09 |

- **Every series repriced at the same moment, ~13:18 UTC.** Rungs that were 8–47¢ on the winning side at 09:00
  (e.g. Hormuz weekly >16 at 32¢, >18 at 8¢; Hormuz peak >6 at 12¢; Bab el-Mandeb >200 at 29¢) were all 99–100¢ by 13:18:30.
- **Seconds a wrong-side rung stayed buyable after OUR feed updated: 0** on all 63 rungs. At the moment our poll first
  returned new data, every winning side was already 99–100¢. Volume available at stale (≤95¢) prices after our signal: none.
- PortWatch evidently publishes all chokepoints together at ~13:17 UTC, but our ArcGIS per-port query kept returning the old
  week for another **3 min (Panama) to 56 min (Bab el-Mandeb)** — a cached response, not a late publish. Faster traders
  are reading an uncached source.

## What it would take

1. A feed that sees the ~13:17 publish within seconds: cache-busting the ArcGIS query (unique `where`/param per poll),
   the layer's `lastEditDate` metadata endpoint, or the PortWatch download CSV. Untested.
2. Even then, the window is at most ~30–60 s (all five series moved within 33 s of each other), and competing bots
   already take it. Treat this as a speed race we currently lose; no recommendation to trade it.

Pre-release, the 09:00 prices were wide (several rungs 30–70¢), so the only other angle is forecasting the weekly count
before release — a modelling question, not a latency one.
