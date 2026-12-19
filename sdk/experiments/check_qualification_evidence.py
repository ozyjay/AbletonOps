"""Check deterministic fixtures and a campaign's recording/denial probe evidence."""
import argparse
import json
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark_agent import CASES, evaluate, options
from benchmark_competency import expected
from compare_qualification import evidence
from competency_cases import schedule
from opencode.campaign import read_json, write_json
from opencode.reference import PROBES


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def single_call_passed(calls):
    expected_cells = set(product(range(2), ("original", "reverse", "shuffle"), range(3), CASES))
    actual_cells = {(row["repeat"], row["order"], row["variant"], row["case"]) for row in calls}
    if len(calls) != len(expected_cells) or actual_cells != expected_cells:
        return False
    with TemporaryDirectory() as scratch:
        for row in calls:
            case = row["case"]
            profile, tool, arguments, _ = CASES[case]
            message = {"tool_calls": [{"function": {"name": tool, "arguments": arguments}}]} if tool else {
                "content": "BLOCKED"
            }
            if (row["model"] != "fixture" or row["profile"] != profile or row["message"] != message
                    or row["passed"] is not True or row["writes"] != 0):
                return False
            observed = evaluate(options(profile, Path(scratch)), case, message)
            if observed["passed"] is not True:
                return False
    return True


def check(fixture, replay, campaign):
    calls = rows(evidence(fixture) / "fixture.jsonl")
    replays = rows(evidence(replay) / "trials.jsonl")
    folder = evidence(campaign)
    plan = read_json(folder / "plan.json")
    probes = [read_json(path) for path in folder.glob("*.preflight.json")]
    actual = [(r["route"], r["case"], r["kit"], r["variant"], r["repeat"]) for r in replays]
    oracle_ok = single_call_passed(calls)
    replay_ok = (actual == list(schedule()) and all(
        r["outcome"] == expected(r["route"], r["case"]) and r["host_writes"] == 0 for r in replays))
    results = {}
    for model in plan["models"]:
        tag = model["tag"]
        model_probes = [row for row in probes if row["model"] == tag]
        passed = [row for row in model_probes if not row.get("error") and row["turns"] == 2]
        recorded = {row["case"] for row in passed if row["mode"] == "probe" and len(row["events"]) == 1
                    and "error" not in row["events"][0]["result"]}
        denied = any(not row["events"] and sorted(row["blocked"]) == sorted(name for name, _ in PROBES)
                     for row in passed if row["mode"] == "deny")
        results[tag] = recorded == {"positive", "offline"} and denied and len(passed) == len(model_probes)
    return {"oracle": oracle_ok, "replay": replay_ok, "probes": results,
            "passed": oracle_ok and replay_ok and bool(results) and all(results.values()),
            "fixture_evidence": fixture, "replay_evidence": replay, "campaign": campaign,
            "campaign_run_id": plan["run_id"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture")
    parser.add_argument("replay")
    parser.add_argument("campaign")
    args = parser.parse_args()
    result = check(args.fixture, args.replay, args.campaign)
    write_json(evidence(args.campaign) / "checks.json", result)
    print(result)
    if not result["passed"]:
        parser.exit(1)


if __name__ == "__main__":
    main()
