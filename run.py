"""Seed 2 entry point. Default: tests, then collect/resume the full live study and analyze saved results."""
import argparse
from copy import deepcopy
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from experiment import collect, read, save, validate_config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--test", action="store_true", help="Offline unit tests only")
    mode.add_argument("--plan", action="store_true", help="Print call budget, no collection")
    mode.add_argument("--demo", action="store_true", help="Offline synthetic end-to-end run; never use the API")
    mode.add_argument("--analyze", action="store_true", help="Reanalyze the saved --run without API access")
    mode.add_argument("--live", action="store_true", help="USER ONLY: paid API collection (default when no mode is specified)")
    parser.add_argument("--config", type=Path, default=ROOT / "config.json")
    parser.add_argument("--run", help="Folder name under results/, e.g. main or fallback")
    parser.add_argument("--fallback", action="store_true", help="Use 5 sessions per cell, retaining both games/families")
    parser.add_argument("--max-calls", type=int, default=None, help="Optional attempt limit; default unlimited")
    parser.add_argument("--max-usd", type=float, default=None, help="Optional estimated USD limit; default unlimited")
    args = parser.parse_args()
    args.live = args.live or not any((args.test, args.plan, args.demo, args.analyze))
    c = deepcopy(read(args.config))
    validate_config(c)
    if args.fallback:
        c["sessions"] = c["fallback_sessions"]
        if c.get("attempt_budget") is not None:
            c["attempt_budget"] = min(c["attempt_budget"], int(4*c["sessions"]*c["rounds"]*2*1.1))
    if args.plan:
        calls = 4*c["sessions"]*c["rounds"]*2
        print(f"2 games x 2 families x {c['sessions']} sessions x 30 rounds x 2 players = {calls} decisions.")
        print(f"Optional attempt/dollar limits: {args.max_calls} / {args.max_usd} (None = unlimited).")
        print("Default: no total spending/call caps; retry temporary failures. Stop on quota/auth or repeated unusable responses.")
        print("Cost = sum(input_tokens * input_rate + output_tokens * output_rate) / 1,000,000.")
        print("Illustration only: 1,500 input + 32 output tokens at $1/$5 per million:")
        print(f"  ${calls*(1500+32*5)/1e6:.3f}; current output allowance per call: {c['max_tokens']} tokens.")
        print("These are assumptions, not verified prices or guaranteed token counts. Fill actual rates in config.json.")
        return
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-v"],
                   cwd=ROOT, check=True)
    if args.test:
        return
    name = args.run or ("fallback" if args.fallback and args.live else "main" if args.live else "demo")
    if not name or name in (".", "..") or any(x in name for x in ('/', '\\', ':')):
        raise ValueError("--run must be a single folder name under results")
    out = ROOT / "results" / name
    if args.analyze:
        if not args.run:
            raise ValueError("--analyze requires --run so the dataset is explicit")
        state = read(out / "run.json")
    else:
        state = collect(ROOT, out, c, "live" if args.live else "demo", args.max_calls, args.max_usd)
        packages = {}
        for p in ("numpy", "matplotlib", "openai", "python-dotenv"):
            try:
                packages[p] = version(p)
            except PackageNotFoundError:
                packages[p] = "not installed"
        save(out / "runtime.json", {"python": sys.version, "packages": packages})
    from analysis import analyze
    analyze(state, out)
    print(f"{'Complete' if state['complete'] else 'Paused/partial'} | {state['spec']['mode']} | {out}")
    print("Raw prompts/responses: run.json; metrics and plots: summary.md, summary.json, figures/.")
    if state.get("stop_reason") == "tamu_spending_limit":
        print("TAMU reported its spending/quota limit. Progress saved; rerun after your allowance resets.")
    if state.get("stop_reason") == "authentication":
        print("TAMU rejected authentication. Refresh .env credentials, then rerun; no automatic retry.")
    if state.get("stop_reason") == "repeated_invalid_response":
        print("Repeated unusable model output; inspect response_issue and finish_reason in run.json before retrying.")
    if not state["complete"]:
        print("Rerun the SAME user command to resume; successful decisions are reused.")


if __name__ == "__main__":
    # Let plain `python run.py` reuse an installed project/class environment.
    from importlib.util import find_spec
    required = ("numpy", "matplotlib", "openai", "dotenv")
    if any(find_spec(name) is None for name in required):
        candidates = (ROOT / ".venv/Scripts/python.exe", ROOT.parent / "PA2/.venv/Scripts/python.exe")
        for candidate in candidates:
            if candidate.is_file() and candidate.resolve() != Path(sys.executable).resolve():
                probe = subprocess.run([str(candidate), "-c",
                    "import numpy, matplotlib, openai, dotenv"], capture_output=True)
                if probe.returncode == 0:
                    print(f"Using installed dependencies: {candidate}", flush=True)
                    raise SystemExit(subprocess.run([str(candidate), str(ROOT / "run.py"), *sys.argv[1:]]).returncode)
        print("Missing dependencies. Run: python -m pip install -r requirements.txt", file=sys.stderr)
        raise SystemExit(1)
    try:
        main()
    except KeyboardInterrupt:
        print("Interrupted. Saved decisions are retained.", file=sys.stderr)
        raise SystemExit(130)
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        raise SystemExit(1)
