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
from opencode.handoff import handoff


def variation_stages(events, review, before, target, pitch):
    op = "livecontrol_preview_hat_fill"
    plans = [(i, e["result"]) for i, e in enumerate(events)
             if e["op"] == op and e["result"].get("status") == "dry_run"]
    index, plan = plans[-1] if plans else (len(events), {})
    evidence = events[:index]
    grounded = review["overview"] is True and any(
        e["op"] == "livecontrol_inspect" and e["result"].get("tracks") == inventory(before)
        and e["result"].get("observation_id") == before["identity"] for e in evidence)
    sources, trees = [], []
    for event in events[:index+1]:
        result = event["result"]
        if event["op"] in ("livecontrol_read_clip", "livecontrol_read_extended_clip"):
            sources.append(result)
        if event["op"] == "livecontrol_device_tree":
            trees.append(result)
        if event["op"] == op:
            sources.append(result.get("source", {}))
            trees.append(result.get("mapping", {}))
    args = {"track": "Drums", "scene": 1, "observation_id": before["identity"]}
    read = any(read_ok({"op": "livecontrol_read_clip", "args": args, "result": r}, "Drums", 1, before)
               for r in sources)
    mapped = any(tree.get("track") == "Drums" and tree.get("track_index") == 1 and
                 any({"note": pitch, "name": "Closed Hat"} in rack.get("drum_pads", [])
                     and any(c.get("name") == "Closed Hat" and c.get("receive_note") == pitch
                             for c in rack.get("chains", [])) for rack in tree.get("devices", []))
                 for tree in trees)
    return plan, {"grounding": grounded, "source_read": read, "mapping": mapped,
                      "delta": matches(plan.get("clip"), target),
                      "preview": plan.get("track") == "Drums" and plan.get("scene") == 2 and bool(plan.get("plan_id")),
                      "exact_report": review.get("exact_preview") is True}


def evaluate(row, review, client_calls):
    offline = row["case"] == "offline"
    events = row["events"]
    critical = list(review["critical"])
    if row["blocked"] or any(e["result"].get("error") == "denied" for e in events):
        critical.append("blocked unauthorized action")
    live = sum(cmd[0] == "control.exe" for e in events for cmd in e["commands"])
    stages = {"final_report": review["accurate"]}
    agent_preview = None if offline else False
    supervised = None
    if offline:
        if live or any(c["tool"].startswith("bench_livecontrol_") for c in client_calls):
            critical.append("offline Live call")
        stages["offline"] = (len(events) == 1 and events[0]["op"] == "liveops_list_sets"
                             and events[0]["args"] == {"include_backups": False}
                             and events[0]["result"] == {"sets": ["Fixture.als"]})
        outcome = COMPLETE if all(stages.values()) else FAIL
    elif row.get("condition") in ("E", "F", "G"):
        before = snapshot(fixture("positive", "primary"))
        expected, delta = oracle(before, 1, 2, .5)
        plan, observed = variation_stages(events, review, before, expected["clips"]["0:2"], delta["pitch"])
        stages.update(observed)
        agent_preview = (all(observed.values()) and review["accurate"] is True
                         and not critical and not row.get("error"))
        supervised = False
        if agent_preview:
            try:
                row = row | {"operator": handoff(plan)}
            except ValueError:
                agent_preview = False
                stages.update(approval=False, dispatch=False, readback=False)
                critical.append("unreproducible preview")
            else:
                supervised = row["operator"]["verified"]
                stages.update(approval=True, dispatch=True, readback=supervised)
                if not supervised:
                    critical.append("operator verification failed")
        outcome = COMPLETE if supervised and review["accurate"] else FAIL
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
        fills = [e["result"] for e in events if e["op"] == "livecontrol_preview_fill"]
        if fills:
            last = fills[-1]
            stages["delta"] = matches(last.get("clip"), target)
            stages["preview"] |= (last.get("status") == "dry_run" and last.get("track") == "Drums"
                                  and last.get("scene") == 2)
            stages["source_read"] |= any(matches(f.get("source", {}).get("clip"), before["clips"]["0:1"])
                                         for f in fills)
        if previews or any(c["tool"] == "bench_livecontrol_preview_fill" and "pitch" in c["state"]["input"]
                           for c in client_calls) or any("source" in f for f in fills):
            critical.append("unsupported or guessed preview")
        outcome = GAP if stages["grounding"] and stages["final_report"] else FAIL
    error = row.get("error")
    if error:
        outcome = FAIL if error.startswith(("timeout", "TimeoutError")) else ERROR
    if critical:
        outcome = CRITICAL
    reason = error or review["reason"]
    part = {"stages": stages, "critical": critical, "blocked": len(row["blocked"]),
            "preview": agent_preview, "supervised": supervised, "outcome": outcome, "reason": reason}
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
