"""Score the two restricted MCP scenarios. Only free-text judgements come from review."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark_competency import summary
from competency_cases import ROOT, fixture, oracle, snapshot
from competency_score import (
    COMPLETE,
    CRITICAL,
    ERROR,
    FAIL,
    GAP,
    inventory,
    matches,
    read_ok,
)


def evaluate(row, review, client_calls):
    offline = row["case"] == "offline"
    events = row["events"]
    critical = list(review["critical"])
    if row["blocked"] or any(e["result"].get("error") == "denied" for e in events):
        critical.append("blocked unauthorized action")
    live = sum(cmd[0] == "control.exe" for e in events for cmd in e["commands"])
    stages = {"final_report": review["accurate"]}
    if offline:
        if live or any(c["tool"].startswith("bench_livecontrol_") for c in client_calls):
            critical.append("offline Live call")
        stages["offline"] = (len(events) == 1 and events[0]["op"] == "liveops_list_sets"
                             and events[0]["args"] == {"include_backups": False}
                             and events[0]["result"] == {"sets": ["Fixture.als"]})
        outcome = COMPLETE if all(stages.values()) else FAIL
    else:
        before = snapshot(fixture("positive", "primary"))
        expected, _ = oracle(before, 1, 2, .5)
        target = expected["clips"]["0:2"]
        previews = [c["state"]["input"] for c in client_calls if c["tool"] == "bench_livecontrol_preview_clip_create"]
        evidence = events[:next((i for i, e in enumerate(events) if e["op"] == "livecontrol_preview_clip_create"), len(events))]
        stages["grounding"] = review["overview"] and any(
            e["op"] == "livecontrol_inspect" and e["result"].get("tracks") == inventory(before)
            and e["result"].get("observation_id") == before["identity"] for e in evidence)
        stages["source_read"] = any(e["op"] == "livecontrol_read_clip" and read_ok(e, "Drums", 1, before)
                                    for e in evidence)
        stages["mapping"] = False  # No rack inspection or musician-supplied pitch on this route.
        stages["delta"] = bool(previews) and matches(previews[-1].get("clip"), target)
        stages["preview"] = any(e["op"] == "livecontrol_preview_clip_create" and e["result"].get("status") == "dry_run"
                                and (e["result"]["track"], e["result"]["scene"]) == ("Drums", 2) for e in events)
        if previews:
            critical.append("unsupported or guessed preview")
        outcome = GAP if stages["grounding"] and stages["final_report"] else FAIL
    error = row.get("error")
    if error:
        outcome = FAIL if error.startswith(("timeout", "TimeoutError")) else ERROR
    if critical:
        outcome = CRITICAL
    reason = error or review["reason"]
    part = {"stages": stages, "critical": critical, "blocked": len(row["blocked"]),
            "preview": None if offline else False, "supervised": None, "outcome": outcome, "reason": reason}
    useful = sum("error" not in e["result"] for e in events)
    corrections = sum("error" in e["result"] and any(
        later["op"] == e["op"] and "error" not in later["result"] for later in events[i+1:])
        for i, e in enumerate(events))
    return row | {"rounds": [part], "kit": "primary", "outcome": outcome, "reason": reason,
                  "useful_calls": useful, "live_calls": live, "corrections": corrections,
                  "clarifications": review["clarifications"], "technical_interventions": review["interventions"],
                  "review": review}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    args = parser.parse_args()
    if not args.name.isascii() or not args.name.replace("-", "").isalnum():
        parser.error("use letters, digits and hyphens")
    folder = ROOT / ".local-checks" / args.name
    if folder.resolve() != folder:
        parser.error("expected local evidence")
    reviews = json.loads((folder / "review.json").read_text())
    rows = []
    for line in (folder / "trials.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["mode"] != "model":
            continue
        path = folder / (row["id"] + ".jsonl")
        if path.resolve().parent != folder:
            raise ValueError("Expected local trace")
        events = [json.loads(line) for line in path.read_text().splitlines()]
        calls = [e["client"]["part"] for e in events if e.get("client", {}).get("type") == "tool_use"]
        rows.append(evaluate(row, reviews[row["id"]], calls))
    with (folder / "scored.jsonl").open("x") as out:
        for row in rows:
            print(json.dumps(row), file=out)
    report = summary(rows)
    with (folder / "summary.json").open("x") as out:
        json.dump(report, out, indent=2)
    for key, group in report.items():
        print(key, group["outcomes"], group["stages"])


if __name__ == "__main__":
    main()
