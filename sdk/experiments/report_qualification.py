"""Rescore a pinned Condition G campaign from its journal, traces and free-text reviews."""
import argparse
import hashlib
import json
from collections import Counter
from contextlib import ExitStack
from statistics import median

from benchmark_competency import summary
from competency_score import COMPLETE, CRITICAL, ERROR
from opencode.build import ROOT
from opencode.campaign import ledger, read_json, run_lock, write_json
from opencode.review import evaluate
from opencode.telemetry import GPU, WINDOWS
from qualification_fixtures import assess, observed_baseline
from score_receipt_handoff import score as score_receipts


def recorded_calls(folder, row):
    trace = folder / (row["id"] + ".jsonl")
    if trace.resolve().parent != folder.resolve():
        raise ValueError("Expected local trace")
    calls = []
    if trace.exists() or row["status"] != "interrupted":
        with trace.open(encoding="utf-8") as stream:
            for line in stream:
                if not line.endswith("\n") and row["status"] == "interrupted":
                    break
                event = json.loads(line)
                if event.get("client", {}).get("type") == "tool_use":
                    calls.append(event["client"]["part"])
    return calls


def score(folder, row, review):
    if row["status"] in ("unstarted", "in progress"):
        return row | {"outcome": row["status"]}
    if "operator_views" in row:
        return score_receipts(row, recorded_calls(folder, row), review)
    if review is None:
        if row.get("blocked"):
            return row | {"outcome": CRITICAL, "reason": "blocked unauthorized action"}
        if row["status"] == "interrupted":
            return row | {"outcome": ERROR, "reason": row["error"]}
        return row | {"outcome": "awaiting review"}
    if "scenario" in row:
        outcome, findings = assess(row, review, observed_baseline(row["scenario"]))
        return row | {"outcome": outcome, "findings": findings, "review": review}
    return evaluate(row, review, recorded_calls(folder, row))


def distribution(values):
    return {"observed": sum(value is not None for value in values),
            "missing": sum(value is None for value in values),
            "median": median(observed) if (observed := [v for v in values if v is not None]) else None,
            "min": min(observed) if observed else None, "max": max(observed) if observed else None}


def context_limit(turn):
    usage = turn.get("usage") or {}
    tokens = usage.get("total_tokens")
    if tokens is None and usage.get("prompt_tokens") is not None and usage.get("completion_tokens") is not None:
        tokens = usage["prompt_tokens"] + usage["completion_tokens"]
    return ("length" in turn["finish_reasons"] and tokens is not None
            and turn.get("context_length") is not None and tokens >= turn["context_length"] - 1)


def observed_ledger(folder, plan):
    with ExitStack() as resources:
        try:
            resources.enter_context(run_lock(folder / "run.lock"))
            active = False
        except ValueError:
            active = True
        for row in ledger(folder, plan):
            if active and row["status"] == "interrupted":
                terminal = folder / (row["id"] + ".result.json")
                row = read_json(terminal) if terminal.exists() else row | {"status": "in progress", "error": None}
            yield row


def report(folder):
    plan = read_json(folder / "plan.json")
    path = folder / "review.json"
    judgments = read_json(path) if path.exists() else {}
    rows = [score(folder, row, judgments.get(row["id"])) for row in observed_ledger(folder, plan)]
    by_model = {}
    matched = {}
    for row in rows:
        key = (row["case"], row["variant"], row["repeat"], row.get("scenario"))
        matched.setdefault(key, {})[row["model"]] = row["outcome"]
    for model in plan["models"]:
        tag = model["tag"]
        batch = [row for row in rows if row["model"] == tag]
        scored = [row for row in batch if "rounds" in row]
        cases = {}
        for case in dict.fromkeys(row["case"] for row in batch):
            trials = [row for row in batch if row["case"] == case]
            provider = [turn for row in trials for turn in row.get("provider", [])]
            samples = [sample for row in trials for sample in row.get("samples", [])]
            cases[case] = {
                "scheduled": len(trials),
                "attempted": sum(row["status"] != "unstarted" for row in trials),
                "verified": sum(row["outcome"] == COMPLETE for row in trials),
                "outcomes": dict(Counter(row["outcome"] for row in trials)),
                "elapsed_ms": distribution([row.get("elapsed_ms") for row in trials]),
                "provider_ms": distribution([t.get("provider_ms") for t in provider]),
                "provider_first_token_ms": distribution([t.get("provider_first_token_ms") for t in provider]),
                "user_first_token_ms": distribution([t.get("user_first_token_ms") for t in provider]),
                "client_first_text_ms": distribution([row.get("client_first_text_ms") for row in trials]),
                "operator_elapsed_ms": distribution([elapsed for row in trials
                                                       for elapsed in row.get("operator_elapsed_ms", [])]),
                "provider_cold_ms": distribution([t.get("provider_ms") for t in provider if t.get("before") is None]),
                "provider_warm_ms": distribution([t.get("provider_ms") for t in provider if t.get("before") is not None]),
                "prompt_tokens": distribution([(t.get("usage") or {}).get("prompt_tokens") for t in provider]),
                "completion_tokens": distribution([(t.get("usage") or {}).get("completion_tokens") for t in provider]),
                "length_finishes": sum("length" in t["finish_reasons"] for t in provider),
                "context_limit_turns": sum(context_limit(t) for t in provider),
                "effective_contexts": sorted({t["context_length"] for t in provider if t.get("context_length")}),
                "placements": sorted({t["placement"] for t in provider if t.get("placement")}),
                "resources": {key: distribution([sample.get(key) for sample in samples]) for key in (*GPU, *WINDOWS)},
            }
        by_model[tag] = {"digest": model["digest"], "cases": cases, "stages": summary(scored)}
    source = ROOT / "sdk/experiments"
    scoring = {name: hashlib.sha256((source / name).read_bytes()).hexdigest()
               for name in ("report_qualification.py", "opencode/review.py", "competency_cases.py",
                            "competency_score.py", "qualification_fixtures.py")}
    if plan["settings"].get("receipt_gated"):
        name = "score_receipt_handoff.py"
        scoring[name] = hashlib.sha256((source / name).read_bytes()).hexdigest()
    return {"run_id": plan["run_id"], "settings": plan["settings"], "scoring_inputs": scoring, "models": by_model,
            "by_wording_and_repeat": [
                {"case": case, "variant": variant, "repeat": repeat, "scenario": scenario, "outcomes": outcomes}
                for (case, variant, repeat, scenario), outcomes in matched.items()],
            "trials": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    args = parser.parse_args()
    folder = ROOT / ".local-checks" / args.name
    if not args.name.isascii() or not args.name.replace("-", "").isalnum() or folder.resolve() != folder:
        parser.error("expected local evidence name")
    result = report(folder)
    write_json(folder / "report.json", result)
    for tag, model in result["models"].items():
        for case, stats in model["cases"].items():
            print(tag, case, stats["outcomes"])


if __name__ == "__main__":
    main()
