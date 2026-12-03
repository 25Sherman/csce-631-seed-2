# Full collection and resume

Run from course_project:

```powershell
python run.py
```

This runs local tests and starts/resumes all 40 sessions (2,400 valid decisions) in results/main. It has **no default internal dollar, call-count, or per-decision retry limit**. The optional --max-calls/--max-usd flags still exist for explicitly limited runs and diagnostics; you do not need them. Config attempt_budget, total_budget_usd, and max_attempts_per_decision are null, meaning unlimited. Unlike the earlier null pricing fields, these null limits intentionally disable caps.

## Retry and stop behavior

- Network/timeouts, ordinary HTTP 429 rate limits, server errors and malformed/truncated action responses retry with a delay. Delay grows to 60 seconds; a longer numeric provider Retry-After is respected. This is a delay, not an attempt cap.
- An explicit TAMU spending/quota message saves progress and stops. It does not wait for midnight or restart automatically.
- Authentication rejected/expired (HTTP 401/403) saves progress and stops immediately. Refresh .env when you return, then rerun.
- Unsupported model/invalid request and unexpected technical errors stop with an error rather than loop indefinitely. Disk errors, failed local tests, or lost power can also prevent progress; no software can promise to stop only for quota.
- Every valid saved decision is reused on resume, including a first player's pending choice. A request interrupted before its response was saved may need repeating and may already have been billed.

## Remembering the quota time

The console prints the stop time. results/main/run.json contains:

- stop_reason: tamu_spending_limit or authentication.
- stop_info.received_at_utc and received_at_local: exact time the collector observed the message; local time includes its UTC offset.
- For spending limits only: stop_info.twenty_four_hours_later_utc and twenty_four_hours_later_local.
- stop_info.reset_time_confirmed: false. These are 24-hour reminders, NOT a verified gateway reset schedule.
- stop_events: persistent history of these events, retained after you resume successfully. Current stop_reason/stop_info clear when collection resumes; history remains.

To display the most recent stop from PowerShell:

```powershell
(Get-Content results\main\run.json -Raw | ConvertFrom-Json).stop_events | Select-Object -Last 1
```

When you return, resolve authentication if necessary, or wait until TAMU restores allowance, then run `python run.py` again. Running again before allowance resets will stop again when TAMU rejects the request. The saved times are observations of the messages, not the moment you originally exhausted the allowance.

## Configuration

The scientific settings remain 2 games x 2 families x 10 independent sessions x 30 rounds, full prior history, 10-round windows, .10 TV stability tolerance, and 2,000 whole-session bootstrap resamples. The response-token cap is a fixed request parameter, not a total-spend stop; no actions are fabricated if it is exceeded. Repeated invalid output remains visible in the logs and may consume quota.

Prices are only estimates, not enforcement: Haiku 4.5 input/output $1/$5 per million; GPT-5 mini $.25/$2. Published provider rates may differ from TAMU billing. Sources: https://platform.claude.com/docs/en/models/haiku-4-5/overview and https://developers.openai.com/api/docs/models/gpt-5-mini . Current gateway model/parameter support is not verified; OpenAI's public page marks GPT-5 mini deprecated, which does not establish availability of TAMU's protected alias.

Keep the computer awake and connected. Do not change config/source or delete results/main during an ongoing study; .env credentials may be refreshed without changing the experimental specification. Data collection finishes at `Complete | live` with 40 complete sessions, 10 in each cell. This update was made before any real main run existed; old synthetic demo source hashes remain intentionally preserved.

All 52 distinct offline tests passed after this update (13 original + 39 diagnostics). Evidence: local_test/runs/20261101_221549/REPORT.md. Tests use fake responses, not real requests. The assistant has not accessed .env or launched collection.
