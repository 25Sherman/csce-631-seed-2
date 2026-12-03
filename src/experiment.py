"""Sequential requests with simultaneous information, per-decision checkpoints."""
import hashlib
import json
import os
from pathlib import Path
import random
import re
import time
from datetime import datetime, timedelta, timezone

from games import GAMES, PROMPT_VERSION, messages


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    # Windows indexers/virus scanners can briefly hold a checkpoint open.
    for retry in range(6):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            if retry == 5:
                raise
            time.sleep(.05 * (retry + 1))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def validate_config(c):
    for key in ("rounds", "sessions", "fallback_sessions", "window", "bootstrap_samples",
                "max_tokens", "max_response_failures_per_decision"):
        if type(c[key]) is not int or c[key] < 1:
            raise ValueError(f"{key} must be a positive integer")
    if c["rounds"] != 30 or c["window"] != 10:
        raise ValueError("Seed 2 protocol requires 30 rounds and 10-round windows")
    if c["fallback_sessions"] > c["sessions"] or not 0 <= c["tolerance"] <= 1:
        raise ValueError("Invalid fallback size or tolerance")
    models = c["models"]
    if len(models) != 2 or len({m["family"] for m in models}) != 2 or len({m["id"] for m in models}) != 2:
        raise ValueError("Use two distinct model IDs from two distinct families")
    for key in ("max_attempts_per_decision", "attempt_budget", "total_budget_usd"):
        if c.get(key) is not None and c[key] <= 0:
            raise ValueError(f"{key} must be positive or null (unlimited)")
    if c["delay_seconds"] < 0:
        raise ValueError("Invalid budget or delay")
    for model in models:
        for key in ("input_usd_per_million", "output_usd_per_million"):
            v = model[key]
            if v is not None and (not isinstance(v, (int, float)) or not 0 < v < 10000):
                raise ValueError("Rates must be positive finite numbers or null")


def parse_action(text, game):
    """Accept an explicit terminal action declaration; never infer an action."""
    candidate = re.sub(r"\A\s*<think>.*?</think>\s*", "", text,
                       flags=re.IGNORECASE | re.DOTALL)
    if re.search(r"</?think>", candidate, re.IGNORECASE):
        raise ValueError("Unclosed reasoning block; no final action accepted")
    candidate = candidate.strip()
    fence = chr(96) * 3
    if candidate.startswith(fence) and candidate.endswith(fence):
        candidate = re.sub("^" + fence + r"(?:text)?\s*", "", candidate,
                           flags=re.IGNORECASE)[:-3].strip()
    # A final declaration may follow a completed sentence on the same line.
    # Keep rejecting tentative fragments ("maybe ACTION: ...") and conflicting declarations.
    final = re.search(r"(?:\A|(?<=[.!?\n]))[ \t]*ACTION:\s*(\w+)\s*\Z",
                      candidate, re.IGNORECASE)
    explicit = re.findall(r"\bACTION:\s*(\w+)", candidate, re.IGNORECASE)
    if (final and final[1].upper() in game["actions"]
            and {x.upper() for x in explicit} == {final[1].upper()}):
        return game["actions"].index(final[1].upper())
    raise ValueError("Missing or conflicting final ACTION line; no action was substituted")



def make_client(root, c):
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(Path(root) / ".env", override=True, encoding="utf-8-sig")
    key, cookie = (os.getenv(k, "").strip() for k in ("TAMU_API_KEY", "CF_COOKIE"))
    if not key or not cookie:
        raise ValueError("Fill TAMU_API_KEY and CF_COOKIE in .env")
    if not cookie.startswith("CF_Authorization="):
        cookie = "CF_Authorization=" + cookie
    return OpenAI(base_url=c["base_url"], api_key=key,
                  default_headers={"Cookie": cookie}, max_retries=0, timeout=180)


def request(client, prompt, model, c):
    """Streaming is required by the local course guide. No hidden SDK retries."""
    text, usage, finish, returned = "", None, None, set()
    stream = client.chat.completions.create(
        model=model["id"], messages=prompt, temperature=c["temperature"],
        max_tokens=c["max_tokens"], stream=True, stream_options={"include_usage": True})
    try:
        for chunk in stream:
            if getattr(chunk, "model", None):
                returned.add(chunk.model)
            if getattr(chunk, "usage", None):
                usage = chunk.usage.model_dump()
            if chunk.choices:
                text += getattr(chunk.choices[0].delta, "content", None) or ""
                finish = chunk.choices[0].finish_reason or finish
    finally:
        stream.close()
    return {"text": text, "usage": usage, "finish_reason": finish,
            "returned_models": sorted(returned)}


def reserve_cost(prompt, model, c):
    # UTF-8 bytes + message overhead is deliberately loose, not a tokenizer guarantee.
    tokens = sum(len(m["content"].encode("utf-8")) for m in prompt) + 512
    return (tokens * model["input_usd_per_million"]
            + c["max_tokens"] * model["output_usd_per_million"]) / 1e6


def source_hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((Path(root) / "src").glob("*.py"))}


def gateway_diagnostic(exc):
    """Retain useful provider diagnostics without credentials or request headers."""
    body = getattr(exc, "body", None)
    error = body.get("error", body) if isinstance(body, dict) else body
    message = error.get("message", "") if isinstance(error, dict) else error
    code = error.get("code") or error.get("type") if isinstance(error, dict) else None
    if not isinstance(message, str):
        message = ""
    # Only inspect secrets in memory to redact them; never save request/header objects.
    secrets = [os.getenv(name, "") for name in ("TAMU_API_KEY", "CF_COOKIE", "OPENAI_API_KEY")]
    headers = getattr(getattr(exc, "request", None), "headers", {})
    for name in ("authorization", "cookie"):
        value = headers.get(name, "")
        if value:
            secrets.append(value)
            if name == "authorization":
                secrets.append(value.removeprefix("Bearer "))
            else:
                secrets.extend(part.strip().split("=", 1)[-1] for part in value.split(";"))
    for secret in sorted(set(secrets), key=len, reverse=True):
        if secret:
            message = message.replace(secret, "[REDACTED]")
    message = re.sub(r"\b(?:sk-|eyJ)[A-Za-z0-9_.-]+", "[REDACTED]", message)
    message = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [REDACTED]", message)
    message = re.sub(r"(?i)(CF_Authorization=)[^;\s\"'<>]+", r"\1[REDACTED]", message)
    message = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", message)
    safe_code = code if isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", code) else None
    if safe_code and any(secret and secret in safe_code for secret in secrets):
        safe_code = None
    return {"gateway_message": message[:4000] or "Gateway supplied no readable error message.",
            "gateway_code": safe_code}


def failure_kind(exc=None, text=""):
    """Distinguish explicit spending exhaustion from temporary rate limiting."""
    body = getattr(exc, "body", None)
    code = getattr(exc, "code", None)
    if isinstance(body, dict):
        error = body.get("error", body)
        if isinstance(error, dict):
            code = error.get("code") or error.get("type") or code
    # Inspect diagnostics in memory only; never persist exception text/headers.
    detail = " ".join((str(code or ""), str(body or ""), str(exc or ""), text)).lower()
    quota_codes = ("insufficient_quota", "budget_exceeded", "daily_budget_exceeded",
                   "quota_exceeded", "spend_limit_exceeded", "insufficient_balance")
    quota = str(code).lower() in quota_codes or any(code in detail for code in quota_codes)
    quota = quota or bool(re.search(
        r"(?:daily (?:budget|spending limit|limit)|spending limit|spend limit|budget|quota|credits?)"
        r".{0,65}(?:exceeded|exhausted|reached|depleted)|"
        r"(?:reached|exceeded|exhausted).{0,40}(?:daily limit|spending limit|budget|quota)|"
        r"insufficient (?:funds|credits|balance)", detail))
    if quota:
        return "quota"
    status = getattr(exc, "status_code", None)
    if status in (401, 403):
        return "authentication"
    if status in (400, 404, 405, 422):
        return "configuration"
    if status in (408, 409, 429) or (isinstance(status, int) and status >= 500):
        return "retry"
    if isinstance(exc, (ValueError, TimeoutError, ConnectionError)) or (
            exc is not None and type(exc).__name__ in ("APIConnectionError", "APITimeoutError")):
        return "retry"
    return "fatal"


def record_stop(state, path, reason):
    now = datetime.now(timezone.utc)
    info = {"reason": reason, "received_at_utc": now.isoformat(),
            "received_at_local": now.astimezone().isoformat()}
    if reason == "tamu_spending_limit":
        later = now + timedelta(hours=24)
        info.update(twenty_four_hours_later_utc=later.isoformat(),
                    twenty_four_hours_later_local=later.astimezone().isoformat(),
                    reset_time_confirmed=False)
    state["stop_reason"] = reason
    state["stop_info"] = info
    state.setdefault("stop_events", []).append(info.copy())
    save(path, state)
    print(f"Stopped: {reason} at {info['received_at_local']}", flush=True)
    if reason == "tamu_spending_limit":
        print(f"24 hours after that message: {info['twenty_four_hours_later_local']} "
              "(reminder only; TAMU reset time is not confirmed).", flush=True)


def retry_delay(prior, exc=None):
    delay = min(60.0, 2.0 ** min(len(prior), 6))
    response = getattr(exc, "response", None)
    try:
        delay = max(delay, float(response.headers.get("retry-after", 0)))
    except (AttributeError, TypeError, ValueError):
        pass
    return delay


def collect(root, out, c, mode="demo", max_calls=None, spend_limit=None, call=None):
    """A fake callable permits offline transport tests. Only CLI --live supplies a client."""
    validate_config(c)
    if mode not in ("demo", "live") or (max_calls is not None and max_calls < 1) or (spend_limit is not None and spend_limit <= 0):
        raise ValueError("Invalid run mode or invocation budget")
    if mode == "live" and any(m[k] is None for m in c["models"]
                             for k in ("input_usd_per_million", "output_usd_per_million")):
        raise ValueError("Set verified current gateway rates in config.json before live collection")
    out = Path(out)
    path = out / "run.json"
    spec = {"config": c, "mode": mode, "games": GAMES,
            "prompt_version": PROMPT_VERSION, "source_sha256": source_hashes(root)}
    if path.exists():
        state = read(path)
        if state["spec"] != spec:
            raise ValueError("Run configuration/source changed. Restore it or use a new --run name")
    else:
        state = {"spec": spec, "created_utc": datetime.now(timezone.utc).isoformat(),
                 "sessions": {}, "attempts": [], "complete": False}
        save(path, state)
    used, charged = 0, 0.0
    client = make_client(root, c) if mode == "live" and call is None and not state["complete"] else None
    state.pop("stop_reason", None)
    state.pop("stop_info", None)
    # Session index first: each block completes one replicate of ALL four cells.
    for session in range(c["sessions"]):
        for game_id, game in GAMES.items():
            for mi, model in enumerate(c["models"]):
                sid = f"{game_id}:{model['family']}:{session}"
                s = state["sessions"].setdefault(sid, {
                    "game": game_id, "family": model["family"], "replicate": session,
                    "history": [], "decisions": {}})
                for t in range(len(s["history"]), c["rounds"]):
                    for player in (0, 1):
                        key = f"{t}:{player}"
                        if key in s["decisions"]:
                            continue
                        prompt = messages(game, s["history"], player, c["rounds"])
                        if mode == "demo":
                            # Synthetic policies exercise the pipeline; never empirical evidence.
                            seed = f"{c['seed']}:{sid}:{t}:{player}"
                            rng = random.Random(seed)
                            action = (s["history"][-1][1-player] if t else 0)
                            if rng.random() < (0.12 if mi == 0 else 0.35):
                                action = 1-action
                            response = {"text": "ACTION: " + game["actions"][action],
                                        "usage": None, "finish_reason": "stop",
                                        "returned_models": ["SYNTHETIC"]}
                            s["decisions"][key] = {"action": action, "messages": prompt, **response}
                            continue
                        while key not in s["decisions"]:
                            prior = [a for a in state["attempts"] if a["session"] == sid and a["decision"] == key]
                            bad_responses = sum(a.get("response_issue") is not None for a in prior)
                            if bad_responses >= c["max_response_failures_per_decision"]:
                                record_stop(state, path, "repeated_invalid_response")
                                print(f"{sid}/{key}: repeated unusable responses; inspect saved diagnostics before restarting.", flush=True)
                                return state
                            if c.get("max_attempts_per_decision") is not None and len(prior) >= c["max_attempts_per_decision"]:
                                raise RuntimeError(f"Attempt limit for {sid}/{key}; retain logs and investigate")
                            reserve = reserve_cost(prompt, model, c)
                            total = sum(a["charged_usd"] for a in state["attempts"])
                            if ((max_calls is not None and used >= max_calls)
                                    or (spend_limit is not None and charged + reserve > spend_limit)
                                    or (c.get("attempt_budget") is not None and len(state["attempts"]) >= c["attempt_budget"])
                                    or (c.get("total_budget_usd") is not None and total + reserve > c["total_budget_usd"])):
                                save(path, state)
                                return state
                            attempt = {"session": sid, "decision": key, "messages": prompt,
                                       "timestamp": datetime.now(timezone.utc).isoformat(),
                                       "status": "started", "charged_usd": reserve}
                            state["attempts"].append(attempt)
                            save(path, state)  # Reserve before sending, including ambiguous interruptions.
                            used += 1
                            charged += reserve
                            try:
                                if call is None:
                                    if client is None:
                                        client = make_client(root, c)
                                    response = request(client, prompt, model, c)
                                else:
                                    response = call(prompt, model, c)
                                attempt["response"] = response
                                if failure_kind(text=response.get("text", "")) == "quota":
                                    attempt["status"] = "quota"
                                    record_stop(state, path, "tamu_spending_limit")
                                    return state
                                usage = response.get("usage")
                                if usage and all(isinstance(usage.get(k), int) and usage[k] >= 0
                                                 for k in ("prompt_tokens", "completion_tokens")):
                                    actual = (usage["prompt_tokens"] * model["input_usd_per_million"]
                                              + usage["completion_tokens"] * model["output_usd_per_million"]) / 1e6
                                    attempt["charged_usd"] = actual
                                    charged += actual - reserve
                                if response.get("finish_reason") != "stop":
                                    attempt["response_issue"] = "truncated" if response.get("finish_reason") == "length" else "incomplete"
                                    raise ValueError("Completion did not finish normally")
                                try:
                                    action = parse_action(response["text"], game)
                                except ValueError:
                                    attempt["response_issue"] = "invalid_final_action"
                                    raise
                                s["decisions"][key] = {"action": action, "messages": prompt, **response}
                                attempt["status"] = "success"
                            except Exception as exc:
                                # Never serialize exception text, HTTP headers, or credentials.
                                attempt["status"] = "failed"
                                attempt["error_type"] = type(exc).__name__
                                attempt["http_status"] = getattr(exc, "status_code", None)
                                if attempt["http_status"] is not None:
                                    attempt.update(gateway_diagnostic(exc))
                                    print("Gateway error: " + attempt["gateway_message"], flush=True)
                                kind = failure_kind(exc)
                                attempt["error_kind"] = kind
                                if kind == "quota":
                                    record_stop(state, path, "tamu_spending_limit")
                                    return state
                                if kind == "authentication":
                                    record_stop(state, path, "authentication")
                                    return state
                                save(path, state)
                                issue = attempt.get("response_issue")
                                if issue:
                                    response = attempt.get("response", {})
                                    output_tokens = (response.get("usage") or {}).get("completion_tokens", "unknown")
                                    print(f"{sid}/{key}: {issue}; finish={response.get('finish_reason')}; "
                                          f"output_tokens={output_tokens}; allowance={c['max_tokens']}.", flush=True)
                                    if bad_responses + 1 >= c["max_response_failures_per_decision"]:
                                        record_stop(state, path, "repeated_invalid_response")
                                        print("Stopped to avoid repeatedly paying for the same unusable decision. Inspect run.json.", flush=True)
                                        return state
                                if kind == "retry" and c.get("retry_errors", True):
                                    delay = retry_delay(prior, exc)
                                    print(f"Retrying {sid}/{key} in {delay:g}s ({attempt.get('response_issue') or attempt['error_type']}; HTTP {attempt['http_status']}).", flush=True)
                                    time.sleep(delay)
                                    continue
                                record_stop(state, path, "request_rejected" if kind == "configuration" else "request_failed")
                                raise RuntimeError(f"Request failed ({attempt['error_type']}, HTTP "
                                                   f"{attempt['http_status']}); checkpoint retained. "
                                                   "Check credentials/config/quota; rerun manually.") from None
                            save(path, state)
                            time.sleep(c["delay_seconds"])
                    s["history"].append([s["decisions"][f"{t}:{p}"]["action"] for p in (0, 1)])
                    if mode == "live":
                        save(path, state)
    state["complete"] = True
    save(path, state)
    return state
