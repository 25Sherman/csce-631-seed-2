"""Offline session-level statistics, bootstrap uncertainty, and figures."""
import csv
from pathlib import Path

import numpy as np

from experiment import parse_action, save
from games import GAMES, PROFILES, equilibria, messages, profile_distribution


def distribution(history):
    return np.array([sum(tuple(row) == pair for row in history) / len(history)
                     for pair in PROFILES])


def tv(a, b):
    return float(np.abs(np.asarray(a) - np.asarray(b)).sum() / 2)


def metrics(history, game, window=10, tolerance=.1):
    h = np.asarray(history)
    windows = [distribution(h[i:i+window]) for i in range(0, len(h), window)]
    drift = [tv(a, b) for a, b in zip(windows, windows[1:])]
    stable = all(d <= tolerance + 1e-12 for d in drift)
    tail = windows[-1]
    refs = [profile_distribution(p, q) for p, q in equilibria(game)]
    distance = min(tv(tail, ref) for ref in refs)
    p, q = tail[0] + tail[1], tail[0] + tail[2]
    # Best-response gain of the empirical marginal-product strategy, not a repeated-game test.
    a, b = np.array(game["A"]), np.array(game["B"])
    x, y = np.array([p, 1-p]), np.array([q, 1-q])
    nash_gap = max(float((a @ y).max() - x @ a @ y),
                   float((x @ b).max() - x @ b @ y))
    observed = [sum(tail[k] * mat[i, j] for k, (i, j) in enumerate(PROFILES)) for mat in (a, b)]
    cce_gap = max(0.0, float((a @ y).max() - observed[0]),
                  float((x @ b).max() - observed[1]))
    periodic = next((lag for lag in (2, 3, 4, 5)
                     if len(set(map(tuple, h))) > 1 and np.array_equal(h[lag:], h[:-lag])), None)
    label = ("not stabilized" if not stable else "stable, near stage Nash distribution"
             if distance <= tolerance + 1e-12 else "stable, away from stage Nash distributions")
    return {
        "cooperation": float((h == 0).mean()),
        "mutual_cooperation": float(((h[:, 0] == 0) & (h[:, 1] == 0)).mean()),
        "payoff": float(np.mean([game['A'][i][j] + game['B'][i][j] for i, j in h]) / 2),
        "payoff_p1": float(np.mean([game['A'][i][j] for i, j in h])),
        "payoff_p2": float(np.mean([game['B'][i][j] for i, j in h])),
        "stable": float(stable), "max_window_tv": max(drift),
        "tail_nash_tv": distance, "tail_product_nash_gap": nash_gap,
        "tail_cce_gap": cce_gap, "classification": label, "exact_period": periodic,
        "window_profiles": [v.tolist() for v in windows], "window_tv": drift,
    }


def bootstrap(values, samples, seed):
    """Resample independent sessions, never individual dependent rounds/players."""
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    draws = values[rng.integers(0, len(values), (samples, len(values)))].mean(axis=1)
    return {"mean": float(values.mean()), "low": float(np.quantile(draws, .025)),
            "high": float(np.quantile(draws, .975)), "n": len(values)}


def validate_state(state):
    """Reject inconsistent saved actions/history/prompts before scientific analysis."""
    c = state["spec"]["config"]
    if state["spec"]["games"] != GAMES:
        raise ValueError("Saved game definitions differ from this implementation")
    allowed = {m["family"] for m in c["models"]}
    if state["complete"]:
        expected = {f"{game}:{family}:{replicate}" for game in GAMES
                    for family in allowed for replicate in range(c["sessions"])}
        if set(state["sessions"]) != expected:
            raise ValueError("Complete run is missing expected sessions or contains extra sessions")
    for sid, s in state["sessions"].items():
        if (s["game"] not in GAMES or s["family"] not in allowed
                or not 0 <= s["replicate"] < c["sessions"]
                or sid != f"{s['game']}:{s['family']}:{s['replicate']}"):
            raise ValueError("Invalid session identity")
        h = s["history"]
        if state["complete"] and len(h) != c["rounds"]:
            raise ValueError("Complete run contains an unfinished session")
        if len(h) > c["rounds"]:
            raise ValueError("Too many rounds")
        for t, pair in enumerate(h):
            if len(pair) != 2 or any(type(x) is not int or x not in (0, 1) for x in pair):
                raise ValueError("Invalid action profile")
            for player in (0, 1):
                d = s["decisions"].get(f"{t}:{player}")
                if not isinstance(d, dict) or d.get("finish_reason") != "stop":
                    raise ValueError("Missing or unsuccessful saved decision")
                if not isinstance(d.get("text"), str) or parse_action(d["text"], GAMES[s["game"]]) != pair[player]:
                    raise ValueError("Saved response action disagrees with history")
                if d["action"] != pair[player] or d["messages"] != messages(GAMES[s["game"]], h[:t], player, c["rounds"]):
                    raise ValueError("Saved decision/history/prompt mismatch")


def references(c):
    rng = np.random.default_rng(c["seed"])
    result = {}
    for gid, game in GAMES.items():
        result[gid] = []
        for p, q in equilibria(game):
            histories = [[[int(rng.random() >= p), int(rng.random() >= q)]
                          for _ in range(c["rounds"])] for _ in range(c["sessions"])]
            dist = profile_distribution(p, q)
            result[gid].append({"prob_action0": [p, q], "joint_distribution": dist,
                                "expected_cooperation": (p+q)/2,
                                "expected_payoff": sum(dist[k] * (game["A"][i][j] + game["B"][i][j])/2
                                                       for k, (i, j) in enumerate(PROFILES)),
                                "scripted_histories": histories,
                                "session_metrics": [metrics(h, game, c["window"], c["tolerance"]) for h in histories]})
    return result


def analyze(state, out):
    validate_state(state)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    c = state["spec"]["config"]
    rows, groups = [], {}
    for s in state["sessions"].values():
        if len(s["history"]) != c["rounds"]:
            continue
        m = metrics(s["history"], GAMES[s["game"]], c["window"], c["tolerance"])
        rows.append({"game": s["game"], "family": s["family"], "replicate": s["replicate"], **m})
        groups.setdefault((s["game"], s["family"]), []).append(s)
    refs = references(c)
    save(out / "references.json", refs)
    if not rows:
        save(out / "summary.json", {"status": "No completed sessions yet", "mode": state["spec"]["mode"]})
        return
    scalar = [k for k, v in rows[0].items() if isinstance(v, (int, float)) and k != "replicate"]
    scalar = [k for k in scalar if k != "exact_period"]
    summary = {}
    for gid, family in groups:
        selected = [r for r in rows if r["game"] == gid and r["family"] == family]
        summary[f"{gid}:{family}"] = {
            key: bootstrap([r[key] for r in selected], c["bootstrap_samples"], c["seed"])
            for key in scalar}
    contrasts = {}
    keys = list(groups)
    rng = np.random.default_rng(c["seed"])
    for i, first in enumerate(keys):
        for second in keys[i+1:]:
            if first[0] != second[0] and first[1] != second[1]:
                continue
            label = f"{first[0]}:{first[1]} minus {second[0]}:{second[1]}"
            contrasts[label] = {}
            for key in ("cooperation", "payoff", "stable"):
                samples = []
                for cell in (first, second):
                    vals = np.array([r[key] for r in rows if (r["game"], r["family"]) == cell])
                    samples.append(vals[rng.integers(0, len(vals), (c["bootstrap_samples"], len(vals)))].mean(axis=1))
                diff = samples[0] - samples[1]
                contrasts[label][key] = {"mean": summary[':'.join(first)][key]["mean"] - summary[':'.join(second)][key]["mean"],
                                         "low": float(np.quantile(diff, .025)), "high": float(np.quantile(diff, .975))}
    save(out / "summary.json", {"mode": state["spec"]["mode"], "complete": state["complete"],
                               "completed_sessions": len(rows), "expected_sessions": 4*c["sessions"],
                               "cells": summary, "contrasts": contrasts,
                               "charged_or_reserved_usd": sum(a["charged_usd"] for a in state["attempts"]),
                               "attempts": len(state["attempts"])})
    save(out / "session_metrics.json", rows)
    with (out / "session_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        fields = [k for k in rows[0] if k not in ("window_profiles", "window_tv")]
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# " + ("SYNTHETIC DEMO - not LLM evidence" if state["spec"]["mode"] == "demo" else "Seed 2 observed results"),
             f"\nCompleted sessions: {len(rows)}/{4*c['sessions']}. Only complete sessions enter analysis.",
             "\nMeans and 95% session-bootstrap percentile intervals (2,000 resamples by default).",
             "\n| Game / family | n | Cooperation | Payoff per player | Stable fraction |",
             "|---|---:|---|---|---|"]
    for key, cell in summary.items():
        def fmt(k):
            r = cell[k]
            return f"{r['mean']:.3f} [{r['low']:.3f}, {r['high']:.3f}]"
        lines.append(f"| {key} | {cell['cooperation']['n']} | {fmt('cooperation')} | {fmt('payoff')} | {fmt('stable')} |")
    lines += ["\nIntervals are exploratory with only 5-10 sessions; degenerate intervals do not imply certainty. No multiple-comparison correction.",
              "Stability of frequencies can coexist with cycling. Inspect joint-profile plots, exact-period diagnostics, and raw histories.",
              "Stage-game distribution proximity, Nash gaps and CCE gaps are descriptive diagnostics, not proof of a repeated-game equilibrium.",
              "Payoff scales differ by game; cross-game payoff differences are descriptive.",
              "See session_metrics.csv for classifications and summary.json for independent-bootstrap contrasts."]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    plot(groups, c, refs, out, state["spec"]["mode"])


def plot(groups, c, refs, out, mode):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    figures = out / "figures"
    figures.mkdir(exist_ok=True)
    for (gid, family), sessions in groups.items():
        h = np.array([s["history"] for s in sessions])
        game = GAMES[gid]
        fig, axes = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
        fig.suptitle(f"{'SYNTHETIC DEMO | ' if mode == 'demo' else ''}{game['name']} / {family} | n={len(h)} sessions")
        for player, color in ((0, "#2563eb"), (1, "#db2777")):
            cumulative = np.cumsum(h[:, :, player] == 0, axis=1) / np.arange(1, c["rounds"]+1)
            rng = np.random.default_rng(c["seed"])
            boot = cumulative[rng.integers(0, len(h), (c["bootstrap_samples"], len(h)))].mean(axis=1)
            x = np.arange(1, c["rounds"]+1)
            axes[0, 0].plot(x, cumulative.mean(axis=0), label=f"Player {player+1}", color=color)
            axes[0, 0].fill_between(x, *np.quantile(boot, [.025, .975], axis=0), alpha=.12, color=color)
        axes[0, 0].set(title="Cumulative action-0 frequency (pointwise 95% CI)", ylim=(-.03, 1.03), xlabel="Round")
        for ref in refs[gid]:
            axes[0, 0].axhline(ref["expected_cooperation"], ls=":", color="gray", alpha=.7)
        wp = np.array([[distribution(row[t:t+10]) for t in (0, 10, 20)] for row in h])
        for k, (i, j) in enumerate(PROFILES):
            axes[0, 1].plot([10, 20, 30], wp[:, :, k].mean(axis=0), "o-", label=f"{game['actions'][i]}/{game['actions'][j]}")
        axes[0, 1].set(title="Joint-profile frequency by 10-round window", ylim=(-.03, 1.03), xlabel="Window end")
        for row in wp:
            axes[1, 0].plot([20, 30], [tv(row[0], row[1]), tv(row[1], row[2])], alpha=.4, marker=".")
        axes[1, 0].axhline(c["tolerance"], color="black", ls="--", label="Stability tolerance")
        axes[1, 0].set(title="Session window-to-window total variation", ylim=(-.03, 1.03), xlabel="Window end")
        for s in sessions:
            pay = [(game["A"][i][j] + game["B"][i][j])/2 for i, j in s["history"]]
            axes[1, 1].plot(np.arange(1, 31), np.cumsum(pay)/np.arange(1, 31), alpha=.4)
        for k, ref in enumerate(refs[gid]):
            axes[1, 1].axhline(ref["expected_payoff"], ls="--", label=f"Stage NE {k+1}: {ref['prob_action0']}")
        axes[1, 1].set(title="Session cumulative payoff per player", xlabel="Round", ylabel="Utility points")
        for ax in axes.flat:
            ax.grid(alpha=.2)
            ax.legend(fontsize=7)
        fig.savefig(figures / f"{gid}_{family}.png", dpi=150)
        plt.close(fig)
