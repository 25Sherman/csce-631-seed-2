# SYNTHETIC DEMO - not LLM evidence

Completed sessions: 40/40. Only complete sessions enter analysis.

Means and 95% session-bootstrap percentile intervals (2,000 resamples by default).

| Game / family | n | Cooperation | Payoff per player | Stable fraction |
|---|---:|---|---|---|
| pd:anthropic | 10 | 0.495 [0.418, 0.577] | 2.212 [2.028, 2.402] | 0.000 [0.000, 0.000] |
| pd:openai | 10 | 0.532 [0.470, 0.592] | 2.305 [2.187, 2.420] | 0.000 [0.000, 0.000] |
| stag:anthropic | 10 | 0.553 [0.458, 0.675] | 2.593 [2.320, 2.945] | 0.100 [0.000, 0.300] |
| stag:openai | 10 | 0.527 [0.477, 0.578] | 2.500 [2.335, 2.668] | 0.100 [0.000, 0.300] |

Intervals are exploratory with only 5-10 sessions; degenerate intervals do not imply certainty. No multiple-comparison correction.
Stability of frequencies can coexist with cycling. Inspect joint-profile plots, exact-period diagnostics, and raw histories.
Stage-game distribution proximity, Nash gaps and CCE gaps are descriptive diagnostics, not proof of a repeated-game equilibrium.
Payoff scales differ by game; cross-game payoff differences are descriptive.
See session_metrics.csv for classifications and summary.json for independent-bootstrap contrasts.
