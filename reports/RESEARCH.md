# Research log: what has and hasn't shown an edge

Every test is walk-forward (trained only on earlier data). Results are graded on real lines.
"No" means the idea didn't beat the market after correcting for testing several ideas at once.

| # | Idea | Data | Result | Report |
|---|------|------|--------|--------|
| 1 | Elo + EPA team ratings vs closing spread/total | nflverse 2006-26 | **No.** Ties the close at best; holdout bets lost | summary.md |
| 2 | Injury report × snap share | nflverse 2013-26 | **No** vs the close. It helps a standalone model (p≈0.04), but the market already prices injuries | injuries.md |
| 3 | EDA segments, PCA, KMeans team styles, 6 betting rules | 2006-26 | **No.** 0 of 6 rules survive the Holm correction | eda.md |
| 4 | Unit grades (run O/D, stuff rate, pass pro/rush, explosives) | pbp 2006-26 | **No.** Slightly worse than the base model | units.md |
| 5 | Model edge vs **Tuesday** line predicts movement to the close | Odds API 2020-26 | **Yes, small.** Slope 0.05–0.14, Holm p<0.05. Bets still roughly break-even | early_lines.md |
| 6 | Starting-QB change (new vs previous starter rating) | 2006-26 | The close prices it about right. At the Tuesday line, backing the upgraded side went 60-46 (+8%, p=0.22), **but that assumes the starter was known on Tuesday** | qb.md |
| 7 | Rushing-yards prop simulator vs real 2025 lines | Odds API, 717 RB props | **No.** Market Brier 0.249 vs sim 0.268; best blend +1.6% out-of-sample (p=0.41) | props_backtest.md |
| 8 | Kalshi vs sharp book (Pinnacle no-vig) | live only (no Kalshi history) | **Unknown, being logged.** Some Kalshi prices beat Pinnacle's fair line by 1–6% after fees | paper/kalshi_trades.csv |

## Bugs found and fixed along the way (each one had faked an edge)
- Relocated teams (OAK/SD/STL) not joined to play-by-play → 11% of DEV games had zeroed ratings.
- Game-time **wind** used as a pre-game feature (look-ahead).
- Least-squares totals leaned to overs because misses are right-skewed → now centred on the median.
- Early-line snapshots for **future** weeks returned today's odds → removed, with a guard added.
- Props backtest included **QBs**, whose lines count scrambles but the sim didn't → fake +30% ROI on unders.

## Where an edge could still exist (in order of promise)
1. **Price discrepancies (#8).** Kalshi sometimes lags Pinnacle. This doesn't depend on any model.
   Run `python3 src/kalshi_plays.py` a few times a week; the paper log will show within a season
   whether these bets beat the closing line.
2. **Speed on news (#5, #6).** Lines move toward QB and injury news. The edge is betting in the
   minutes after news breaks. That needs live monitoring (news feed + odds polling), not a weekly model.
3. **Early-week lines (#5).** There is small but real closing-line value. It needs many bets and
   the best price across books to matter.

None of these is proven to make money. Paper-trade them before betting real money.
