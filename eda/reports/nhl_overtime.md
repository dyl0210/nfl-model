# Kalshi NHL "game goes to overtime" (KXNHLOT) — test (Dec 1, 2026)

430 games (Sep 29 - Nov 30), quote ~40-70 min before puck drop, Kalshi fee included.

- Overall: Kalshi avg mid 21.5%, actual OT rate 21.3% -> calibrated. Buy YES every game -8.9%, NO -2.2%.
- Kalshi is NOT flat: OT price correlates -0.79 with favourite strength (pick'ems ~22c, 70%+ favourites ~19c).
- Pick'em games (favourite <= 55%): 159 games, OT 25.8% vs ask 23.0%, buy YES +6.6%, but 95% CI [-22%, +35%];
  first half +16.7%, second half -3.2% -> not stable, likely noise.
- Logistic model (closeness + implied total) fit on first half: better than Kalshi in-sample, WORSE on the second half
  (log-loss 0.502 vs Kalshi 0.495); its bets lost 29% on the held-out half.
Verdict: no edge. Kalshi already prices the real ~22% tie rate (not the naive Poisson 16.5%) and adjusts for closeness.
