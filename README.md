# CSCE 631 — Seed 2

This study compares Claude Haiku 4.5 and GPT-5 mini in the Prisoner’s Dilemma and Stag Hunt. All 2,400 decisions used for the reported findings came from live model responses through the TAMU API. The saved dataset is in `results/main/run.json`.

## Setup

Start in the folder containing `run.py`. The study used Python 3.11.9. Install the dependencies with:

```sh
python -m pip install -r requirements.txt
```

The package versions used for the reported results are recorded in `results/main/runtime.json`.

## Repeat the experiment through the TAMU API

1. Copy `.env.example` to `.env` and enter your own `TAMU_API_KEY` and `CF_COOKIE`.
2. Use the supplied `config.json` for the original model aliases and sampling settings.
3. Start a fresh collection with an unused run name:

   ```sh
   python run.py --live --run replication
   ```

The runner requests one action from each player per round. Both players use the same model and see the same completed rounds before either current move is revealed. Each of the four game and model combinations runs for ten sessions of 30 rounds, giving 40 sessions and 2,400 accepted decisions. The original collection took 2,403 attempts.

Live collection uses your TAMU API allowance. The runner saves progress in `results/replication/run.json`. If collection stops, rerun the same command with the same run name to resume. On completion, the runner generates the summaries and figures in `results/replication/`. A fresh collection can produce different actions because the models sample responses and the gateway may update them.

## Regenerate the reported results from the saved API responses

To reproduce the tables, session classifications and four figures for the exact sample used in the report, run:

```sh
python run.py --analyze --run main
```

This reads the original API checkpoint and runs the analysis offline without credentials. Open `results/main/summary.md` for the aggregate results, `results/main/session_metrics.csv` for the individual sessions and `results/main/figures/` for the plots.
