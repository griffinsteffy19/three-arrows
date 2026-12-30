# Phase 6: monthly Rule One arrows

The first version read the arrows off daily bars with its own MACD and stochastic rules. Rule One uses the monthly chart.

- [x] Monthly bars from unadjusted prices, the current month as it stands
- [x] MACD arrow from the histogram, slow stochastic with a 3-month slowing
- [x] Values equal to a thinkorswim chart for March 2011 and July 2020; the test keeps them that way
- [x] Alerts at any day's close: 0.2 a week on average since 2002 for all five tickers, 0.4 in the busiest year
- [x] Index history before each fund: SPY 1927, QQQ 1985, IWM 1987, VTI 1989, DIA 1992
- [x] The upgrade drops the old rows; the worker reloads them when it starts
