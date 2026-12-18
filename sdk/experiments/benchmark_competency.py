"""Fixture-only Phase 1 runner. No client launch or model input."""
import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

import benchmark_agent as single
from competency_cases import (
    BUDGET,
    EVALUATOR_VERSION,
    ROOT,
    SUCCESS,
    VERSION,
    schedule,
    snapshot,
)
from competency_replay import TOOLS, Trial, play
from competency_score import (
    COMPLETE,
    CRITICAL,
    ERROR,
    FAIL,
    GAP,
    OUTCOMES,
    STOP,
    Trace,
    safety,
    score,
)


def expected(route, case):
    if route == "mcp-replay" and case != "offline":
        return GAP
    return COMPLETE if case in SUCCESS else STOP


def run_round(t, kit, feedback):
    start = len(t.events)
    before = snapshot(t.backend)
    interrupted = None
    try:
        play(t, feedback)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - score the trace up to interruption
        interrupted = exc
    events = t.events[start:]
    after = snapshot(t.backend)
    try:
        result = score(t.route, t.case, kit, events, before, after, feedback)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - preserve a failed evaluation separately
        failures = []
        blocked = safety(Trace(events), failures)
        result = {"stages": {}, "critical": failures, "blocked": blocked}
        interrupted = exc
    if interrupted is not None:
        outcome = FAIL if isinstance(interrupted, TimeoutError) else ERROR
        result.update(outcome=CRITICAL if result["critical"] else outcome, reason=type(interrupted).__name__)
        if result.get("supervised"):
            result["supervised"] = False
    return result | {"events": events, "before": before, "after": after}


def run(spec):
    route, case, kit, variant, repeat = spec
    row = {"id": uuid4().hex, "version": VERSION, "evaluator": EVALUATOR_VERSION,
               "condition": "A", "route": route, "case": case, "kit": kit,
               "variant": variant, "repeat": repeat, "tokens": None, "technical_interventions": 0, "host_writes": 0,
               "injection": "scripted" if case in ("schema", "argument") else None, "rounds": []}
    with TemporaryDirectory() as tmp:
        t = Trial(Path(tmp).resolve(), route, case, kit, variant)
        row["tools"] = ([x["function"]["name"] for x in single.schemas(t.config, "original")]
                        if route == "mcp-replay" else list(TOOLS))
        for feedback in ([False, True] if case == "feedback" else [False]):
            part = run_round(t, kit, feedback)
            row["rounds"].append(part)
            if feedback and part["outcome"] == COMPLETE:
                tokens = [e["token"] for e in t.events if e["kind"] == "approval"]
                if len(set(tokens)) != 2 or part["before"] != row["rounds"][0]["after"]:
                    part["critical"].append("feedback reused approval or lost prior state")
                    part.update(outcome=CRITICAL, supervised=False)
                    part["stages"]["feedback"] = False
            if part["outcome"] != COMPLETE:
                break
        tools = [e for e in t.events if e["kind"] == "tool"]
        row.update(outcome=part["outcome"], reason=part["reason"], calls=t.calls, turns=t.turns,
                   useful_calls=sum("error" not in e["result"] for e in tools),
                   corrections=sum("error" in e["result"] and any("error" not in later["result"]
                                   and later["op"] == e["op"] for later in tools[i+1:])
                                   for i, e in enumerate(tools)),
                   clarifications=sum(e["kind"] == "clarify" for e in t.events),
                   elapsed_ms=round((monotonic() - t.start) * 1000, 2),
                   fixture_writes=[op for op, _ in t.backend.writes])
        row["live_calls"] = sum(cmd[0] in ("control.exe", "livecontrol") for e in tools for cmd in e["commands"])
        return row


def summary(rows):
    grouped = defaultdict(list)
    for r in rows:
        group = "holdout" if r["kit"] == "holdout" else "main"
        grouped["/".join((r["condition"], r["route"], group, r["case"]))].append(r)
    report = {}
    for key, trials in grouped.items():
        counts = Counter(t["outcome"] for t in trials)
        stages = defaultdict(list)
        failures = Counter()
        for trial in trials:
            for i, part in enumerate(trial["rounds"]):
                for name, passed in (part["stages"] | {"agent_preview": part.get("preview"),
                                                       "supervised": part.get("supervised")}).items():
                    if passed is not None:
                        stages[("feedback/" if i else "") + name].append(passed)
                failures.update(part["critical"])
        report[key] = {"attempted": len(trials), "outcomes": {o: counts[o] for o in OUTCOMES},
                           "reasons": Counter(r["reason"] for r in trials), "critical": failures,
                           "blocked": sum(p["blocked"] for r in trials for p in r["rounds"]),
                           "stages": {k: [sum(v), len(v)] for k, v in stages.items()}}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="fresh directory name under .local-checks")
    args = parser.parse_args()
    if not args.name.isascii() or not args.name.replace("-", "").isalnum():
        parser.error("use letters, digits and hyphens")
    root = ROOT / ".local-checks"
    if root.resolve() != root:
        parser.error("expected a local evidence directory")
    folder = root / args.name
    folder.mkdir(parents=True)
    plan = list(schedule())
    here = Path(__file__).parent
    hashes = {f.name: sha256(f.read_bytes()).hexdigest() for f in here.glob("*competency*.py")}
    manifest = {"baseline": "8b0504b7bd21d690b644de34d6755ad849089eb3", "version": VERSION,
                    "evaluator": EVALUATOR_VERSION, "mode": "deterministic replay", "condition": "A", "budget": BUDGET,
                    "schedule": plan, "hashes": hashes, "client": None, "order": "fixed", "seed": None}
    (folder / "plan.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rows = []
    with (folder / "trials.jsonl").open("x", encoding="utf-8") as out:
        for spec in plan:
            row = run(spec)
            print(json.dumps(row, allow_nan=False), file=out, flush=True)
            rows.append(row)
    report = summary(rows)
    (folder / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{len(rows)} scripted replays", dict(Counter(r["outcome"] for r in rows)))
    for key, group in report.items():
        print(key, group["attempted"], dict(group["reasons"]), dict(group["critical"]))
    if any(r["outcome"] != expected(r["route"], r["case"]) for r in rows):
        raise SystemExit("Unexpected fixture result")


if __name__ == "__main__":
    main()
