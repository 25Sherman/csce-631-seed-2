# Seed 2 observed results

Completed sessions: 40/40. Only complete sessions enter analysis.

Means and 95% session-bootstrap percentile intervals (2,000 resamples by default).

| Game / family | n | Cooperation | Payoff per player | Stable fraction |
|---|---:|---|---|---|
| pd:anthropic | 10 | 0.985 [0.978, 0.992] | 2.978 [2.962, 2.992] | 1.000 [1.000, 1.000] |
| pd:openai | 10 | 0.115 [0.027, 0.273] | 1.272 [1.080, 1.600] | 0.500 [0.200, 0.800] |
| stag:anthropic | 10 | 0.810 [0.532, 1.000] | 3.757 [3.412, 4.000] | 0.800 [0.500, 1.000] |
| stag:openai | 10 | 0.237 [0.037, 0.508] | 3.077 [2.848, 3.378] | 0.500 [0.200, 0.800] |

Intervals are exploratory with only 5-10 sessions; degenerate intervals do not imply certainty. No multiple-comparison correction.
Stability of frequencies can coexist with cycling. Inspect joint-profile plots, exact-period diagnostics, and raw histories.
Stage-game distribution proximity, Nash gaps and CCE gaps are descriptive diagnostics, not proof of a repeated-game equilibrium.
Payoff scales differ by game; cross-game payoff differences are descriptive.
See session_metrics.csv for classifications and summary.json for independent-bootstrap contrasts.
