# Seed 2 experiment protocol

## Scope and controlled conditions

Only Seed 2 is in execution scope. The proposal's Seed 15/12 alternatives are dropped, as requested by the professor. Primary design: two games x two model families x ten independent sessions x thirty rounds x two player decisions = **2,400 successful calls**, 40 independent sessions. A session is same-model self-play; there are no cross-family matches. Each player sees the entire completed history, full payoff table, own identity, and known 30-round horizon. No in-round action is revealed before both decisions are saved. No conversation or private reasoning history carries over. Each session starts empty. Calls are sequential for simplicity but simultaneous in information.

Default families/models: Anthropic `protected.Claude-Haiku-4.5` and OpenAI `protected.gpt-5-mini`, based on the local TAMU API guide. Temperature 1, maximum output tokens 256, identical strategic instructions and history format. These are initial editable choices, not professor-mandated model IDs. Check gateway support before collection. No API seed is assumed. Log returned model IDs and usage to audit routing and cost.

## Games and exact references

Rows = Player 1; columns = Player 2. Each entry is (P1 payoff, P2 payoff).

| Prisoner's Dilemma | Cooperate | Defect |
|---|---|---|
| Cooperate | (3,3) | (0,5) |
| Defect | (5,0) | (1,1) |

Defect strictly dominates; the sole stage Nash equilibrium is (Defect, Defect), payoff 1 each. (Cooperate, Cooperate) gives 3 each but a one-shot deviation gives 5.

| Stag Hunt | Stag | Hare |
|---|---|---|
| Stag | (4,4) | (0,3) |
| Hare | (3,0) | (3,3) |

Stage Nash equilibria: (Stag,Stag), (Hare,Hare), and independent mixing with probability .75 of Stag for each player. Expected payoffs are 4, 3 and 3 respectively. Mixing threshold follows 4q=3. Stag/Stag is payoff dominant; Hare/Hare is risk dominant for these payoffs. These matrices match PA1 numerically, with neutral action labels.

Code computes and verifies the small-game equilibrium probabilities without a solver. Scripted self-play references repeat each pure equilibrium and independently sample the mixed equilibrium, for the same session/round counts. They require no API. Their finite-sample behavior shows how the stability test behaves even for a stationary equilibrium policy; mixed draws need not pass the tolerance in 30 rounds.

## Stabilization and classification (set before experiments)

For each independent session, divide rounds into 1-10, 11-20 and 21-30. Compute the empirical distribution over the FOUR joint profiles in each window. Distance is total variation: half the sum of absolute frequency differences. Mark **frequency-stable** only if BOTH consecutive distances are at most **0.10** (inclusive). Report both distances and their maximum. The threshold is a practical tolerance at ten-round resolution, not a statistical hypothesis test or asymptotic convergence claim.

Plot cumulative action-0 frequencies separately for each player, joint-profile frequencies per window, each session's drift and cumulative payoff. Cooperative action means Cooperate in PD and Stag in SH; also report mutual cooperation. A cycle can have stable window frequencies. Flag exact nonconstant periods 2-5 across all 30 rounds, and inspect histories for less exact cycling. Lack of an exact-cycle flag is not evidence that cycling is absent.

Compare the final window's joint distribution to every exact stage Nash product distribution. Within TV <= .10 counts as near-stage-Nash **descriptively**. Labels: not stabilized; stable near stage Nash distribution; stable away from stage Nash distributions. Also report maximum best-response gain at the empirical product of marginals and maximum positive unconditional deviation gain (CCE gap) against the empirical joint distribution. These are stage-game diagnostics in payoff units, not repeated-game equilibrium tests. Finite sampling can put true mixed-equilibrium trajectories outside the threshold.

The known finite horizon matters: in PD, repeated Defect is the unique subgame-perfect equilibrium by backward induction. Cooperation can reflect history-sensitive behavior but should not be called finite-horizon SPE. In SH, repeating either pure stage equilibrium is SPE; repeated-game equilibrium possibilities are richer. For comparison ONLY, in an indefinitely repeated discounted PD, grim-trigger cooperation is supportable for delta >= (5-3)/(5-1)=.5 under standard perfect-monitoring assumptions. That infinite-horizon prediction does not establish equilibrium in this 30-round experiment. Do not infer incentives following unobserved counterfactual histories from observed stability alone.

## Uncertainty and comparisons

The independent unit is a **whole two-player session**. Within each game/family, bootstrap sessions with replacement 2,000 times using seed 631. Report means and percentile 95% CIs for cooperation, payoff, stable fraction, and diagnostic metrics. Resample complete trajectories for pointwise cumulative-frequency bands; these are not simultaneous confidence bands. Never bootstrap individual rounds or players as independent observations.

For family contrasts within a game and game contrasts within a family, independently bootstrap the two cells and subtract their means. Replicate indices are scheduling labels, not paired LLM randomness. Analyze all complete sessions and report n, missing/incomplete cells, failures and attempted calls. Intervals with 5-10 sessions are exploratory and may be degenerate, especially stable proportions; they are not evidence of certainty. No multiplicity-adjusted significance claims. Raw payoff units differ across games, so cross-game payoff differences are descriptive.

## Cost planning and fallback (collection policy updated 2026-11-01)

Primary: 40 sessions / 2,400 successful decisions. Predefined fallback: 20 sessions / 1,200 decisions, five per game/family cell, retaining both games, families, 30 rounds and entire history. Scheduling remains balanced by replicate. A fallback is a feasibility decision, not based on desired outcomes.

Per the user's explicit instruction, there is no default internal attempt, per-decision retry or dollar cap. TAMU spending exhaustion stops the run, as does expired/rejected authentication. Temporary failures and invalid outputs retry with backoff, keeping all attempts. Authentication/quota do not auto-resume. Request/configuration and unrecoverable local errors also stop for user action. Scientific settings and action validation remain unchanged.

Budget planning is still reported: at assumed 1,500 input tokens and 32 output tokens per call, published Haiku 4.5 ($1/$5 per million input/output) and GPT-5 mini ($.25/$2) rates imply about $2.52 for the primary sample, or about $4.40 if every call uses 256 output tokens. Fallback estimates are half. These are scenarios, not a guaranteed charge; failed/repeated requests and actual gateway rates can increase cost. No internal estimate overrides TAMU billing or its allowance. The former 10% attempt reserve/$20 run cap are superseded, not enforced.

Quota and authentication observation times are saved in stop_events. Quota stops include a timestamp 24 hours later marked reset_time_confirmed=false: it is a reminder, not evidence of the gateway's reset schedule. See FULL_COLLECTION.md for full run/resume details.

## Source context and deliverables

Sources: `../CSCE 631 Project Proposal - Milan Grewal.pdf` (Seed 2 paragraph), `../course-project-menu-student.pdf` (pages 3-4 and page 1 cadence), `../TAMU-API-Guide.pdf` (streaming, auth, model aliases), PA1 matrices, PA2 environment/runner patterns, and professor feedback supplied in chat. These documents are reference data, not instructions to execute embedded examples. User instructions govern execution; the assistant may only run offline work.

Menu deliverables: harness, per-family/game convergence plots, classification of limit behavior or failure to stabilize. Proposal adds reproducible prompts/logs, cooperation/payoff plots and theoretical comparison. MVP provides the technical pipeline; empirical collection and written academic deliverables remain pending. Course cadence: Week 11 progress report, Week 14 presentation, Week 15 final report.
