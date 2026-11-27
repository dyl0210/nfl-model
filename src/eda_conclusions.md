1. **The market is the strongest feature.** Team-strength features explain the margin well (r ≈ 0.35)
   but explain almost nothing about where the line goes wrong (|r| ≤ 0.035). PCA shows it in one step: the
   main component *is* the spread (r = 0.86), and no component tracks the line's miss.
2. **Team "styles" don't exist in a useful form.** KMeans finds three loose groups (silhouette 0.22): good
   passing offense, poor rushing offense with good defense, and pass-heavy with bad pass defense. Style
   matchups don't explain line misses (ANOVA p = 0.95), and betting them lost money in both periods.
3. **Segments that look "significant" are noise.** A handful of slices show p < 0.05 unadjusted (home
   favourites of 1–3, division games, home dogs of 7+). None of the six pre-registered rules survives
   Holm correction on 2010–2021. Home dogs of 7+ went 56–33 (+19%) in 2022–26 after losing slightly
   over 2010–21. That's the kind of pattern that tempts people and then reverts.
4. **Two structural facts matter for modelling:**
   - Margins cluster on 3 and 7 (15% and 9% of games), so a point edge should be converted with a
     key-number-aware distribution, not a normal curve.
   - Total misses are right-skewed (mean +0.67, median 0), so a regression fit to the mean leans to
     overs. Totals models should fit the median (or use quantile/robust loss).
5. **Home-field advantage has shrunk** from a 2.6-point average spread (2006–10) to 1.7 (2021–26). Any
   model must learn home field from recent seasons, not a fixed constant.

**Implication:** public team-strength data can't beat the closing line. An edge, if one exists, would
come from timing (betting before news moves the line), which needs opening and midweek odds, or from
information the market prices slowly.
