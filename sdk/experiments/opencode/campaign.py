"""Run and record a pinned, serial Condition G campaign."""
import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_qualification_fixtures import (
    HANDOFF_GUIDANCE,
    HANDOFF_IMAGE,
    HANDOFF_LABELS,
    LABELS,
    RECEIPT_FILES,
    RECEIPT_IMAGE,
    fixture_inputs,
    guidance_inputs,
    image_id,
    source_inputs,
)
from competency_cases import BUDGET, EVALUATOR_VERSION, PROMPTS, VERSION, schedule
from model_identity import normalized_identity
from opencode import ollama, reference
from opencode.build import DOCKER, ROOT, image_tag
from opencode.telemetry import Samples
from qualification_fixtures import SCENARIOS

VERSIONED_PLAN = 2
HERE = Path(__file__).resolve().parent
MODEL_PIN = re.compile(r"([a-zA-Z0-9][a-zA-Z0-9._:/-]*?)@([0-9a-f]{64})")


def plan_trials(models, run_id, profile="screen"):
    cases = [(case, variant, repeat) for route, case, _, variant, repeat in schedule()
             if route == "mcp-replay"]
    planned = []
    if profile == "qualification":
        cases.extend(("positive", variant, repeat)
                     for repeat in range(2, 6) for variant in range(len(PROMPTS)))
    if profile == "fixtures":
        return [{"id": f"abletonops-{run_id}-{index:03}", "model": model["tag"], "digest": model["digest"],
                 "case": "positive", "variant": 0, "repeat": 0, "scenario": scenario}
                for index, (model, scenario) in enumerate(
                    ((model, scenario) for model in models for scenario in SCENARIOS), 1)]
    repeats = {"context": 1, "screen": 2, "qualification": 6}[profile]
    for repeat in range(repeats):
        for model in models[::1 if repeat % 2 == 0 else -1]:
            for case, variant, attempt in cases:
                if attempt == repeat:
                    planned.append({"id": f"abletonops-{run_id}-{len(planned) + 1:03}",
                                    "model": model["tag"], "digest": model["digest"],
                                    "case": case, "variant": variant, "repeat": repeat})
    return planned


def write_json(path, value):
    pending = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        with pending.open("x", encoding="utf-8") as out:
            json.dump(value, out, indent=2)
            out.flush()
            os.fsync(out.fileno())
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def run_lock(path):
    with path.open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("Campaign is already running") from error
        yield


def now():
    return datetime.now(UTC).isoformat()


def interrupted(folder, spec):
    path = folder / (spec["id"] + ".jsonl")
    events, responses, blocked = [], [], []
    allowed = reference.tools(spec["case"], "G")
    if path.exists():
        with path.open(encoding="utf-8") as trace:
            for line in trace:
                if not line.endswith("\n"):
                    break
                frame = json.loads(line)
                if "chat" in frame:
                    allowed = {tool["function"]["name"] for tool in frame["chat"].get("tools", [])}
                if "tool" in frame:
                    events.append(frame["tool"])
                if "reply" in frame:
                    blocked.extend(op for op in reference.requested(frame["reply"]) if op not in allowed)
                part = frame.get("client", {}).get("part", {})
                if part.get("type") == "text":
                    responses.append(part["text"])
    return spec | {"mode": "model", "route": "opencode-mcp", "condition": "G",
                   "error": "interrupted after start", "events": events, "responses": responses,
                   "blocked": blocked, "elapsed_ms": None, "status": "interrupted"}


def ledger(folder, plan, *, recover=False):
    for spec in plan["schedule"]:
        start_path = folder / (spec["id"] + ".start.json")
        end_path = folder / (spec["id"] + ".result.json")
        started = read_json(start_path) if start_path.exists() else None
        if started is not None and any(started.get(key) != value for key, value in spec.items()):
            raise ValueError("Trial start does not match the plan")
        if end_path.exists():
            row = read_json(end_path)
            if started is None or any(row.get(key) != value for key, value in spec.items()):
                raise ValueError("Trial result does not match the planned start")
            yield row
        elif started is not None:
            row = interrupted(folder, spec)
            if recover:
                write_json(end_path, row)
            yield row
        else:
            yield spec | {"status": "unstarted"}


def manifest(run_id, image, models, settings, port, inventory_digest):
    tracked = [*HERE.glob("*.py"), HERE / "variation-report.md",
               *(HERE.parent / name for name in ("competency_cases.py", "competency_score.py", "competency_replay.py",
                                                  "benchmark_competency.py", "benchmark_agent.py", "abletonops_mcp.py",
                                                  "clip_variation.py", "model_identity.py",
                                                  "qualification_fixtures.py", "qualification_guest.py")),
               *(ROOT / "livecontrol/src/livecontrol").rglob("*.py"),
               ROOT / "livecontrol/tests/memory_backend.py"]
    if settings["handoff_guidance"]:
        tracked.append(HERE.parent / HANDOFF_GUIDANCE)
    if settings.get("receipt_gated"):
        tracked.extend(HERE.parent / name for name in RECEIPT_FILES if HERE.parent / name not in tracked)
    return {"version": VERSIONED_PLAN, "run_id": run_id, "condition": "G", "image": image,
            "client": "OpenCode Build 2.4.3 linux/amd64", "budget": BUDGET, "flags": reference.FLAGS,
            "fixture": VERSION, "evaluator": EVALUATOR_VERSION, "models": models, "settings": settings,
            "inventory_sha256": inventory_digest,
            "host": platform.platform(), "provider": ollama.local("/api/version", 5, port=port)["version"],
            "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "inputs": {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                       for path in sorted(tracked)},
            "schedule": plan_trials(models, run_id, settings["schedule"])}


def select_models(pins, inventory, port):
    available = {entry["name"]: entry for entry in inventory}
    models = []
    for pin in pins:
        match = MODEL_PIN.fullmatch(pin)
        if not match or available.get(match[1], {}).get("digest") != match[2]:
            raise ValueError(f"Expected installed model with matching full digest: {pin}")
        models.append(normalized_identity(ollama.identity(available[match[1]], port)))
    if len({model["digest"] for model in models}) != len(models):
        raise ValueError("Select distinct model digests")
    return models


def tool_result_returned(folder, row):
    with (folder / (row["id"] + ".jsonl")).open(encoding="utf-8") as trace:
        for line in trace:
            messages = json.loads(line).get("chat", {}).get("messages", [])
            calls = {call["id"] for message in messages if message.get("role") == "assistant"
                     for call in message.get("tool_calls", [])
                     if call.get("function", {}).get("name") == "bench_liveops_list_sets"}
            for message in messages:
                if (message.get("role") == "tool" and message.get("tool_call_id") in calls
                        and isinstance(message.get("content"), str)):
                    try:
                        if json.loads(message["content"]) == {"sets": ["Fixture.als"]}:
                            return True
                    except json.JSONDecodeError:
                        continue
    return False


def compatible(folder, plan, model):
    tag = model["tag"]
    settings = plan["settings"]
    receipt = settings.get("receipt_gated", False)

    def attempt(case, variant, repeat, mode):
        row = reference.trial(folder, plan["image"], case, variant, repeat, mode, "G", model=tag, receipt=receipt)
        write_json(folder / (row["id"] + ".preflight.json"), row | {"model": tag})
        return row

    reference.preflight(attempt)
    relay = ollama.Relay(model, settings)
    row = reference.trial(folder, plan["image"], "offline", 0, 0, "model", "G", model=tag,
                          provider=relay, receipt=receipt)
    events = row["events"]
    compatible_context = relay.turns and all(turn["context_length"] == settings["context_length"]
                                            and turn["placement"] == settings["placement"] for turn in relay.turns)
    round_trip = (len(events) == 1 and events[0]["op"] == "liveops_list_sets"
                  and events[0]["result"] == {"sets": ["Fixture.als"]} and row["completed"] == 1
                  and not row["blocked"] and not row.get("error") and tool_result_returned(folder, row))
    # A one-token request through the same runner makes the output limit observable.
    capped = ollama.Relay(model, settings | {"output_reserve": 1})
    cap_row = reference.trial(folder, plan["image"], "offline", 0, 0, "model", "G", model=tag,
                              provider=capped, receipt=receipt)
    cap_verified = bool(capped.turns and "length" in capped.turns[0]["finish_reasons"]
                        and (capped.turns[0]["usage"] or {}).get("completion_tokens") == 1)
    write_json(folder / (row["id"] + ".compatibility.json"),
               {"model": model, "round_trip": round_trip, "context_verified": bool(compatible_context),
                "output_limit_verified": cap_verified, "trial": row, "turns": relay.turns,
                "limit_trial": cap_row, "limit_turns": capped.turns,
                "controls_requested": settings.get("controls", {}),
                "reasoning_observed": any(turn["reasoning_observed"] for turn in relay.turns)})
    if not (round_trip and compatible_context and cap_verified):
        raise ValueError(f"Compatibility preflight failed for {tag}; review saved evidence")


def run_model_trial(folder, plan, model, spec):
    relay = ollama.Relay(model, plan["settings"])
    begin = monotonic()
    wall = now()
    write_json(folder / (spec["id"] + ".start.json"), spec | {"started_at": wall})
    with Samples() as samples:
        observed = reference.trial(folder, plan["image"], spec["case"], spec["variant"], spec["repeat"],
                                   "model", "G", model=spec["model"], name=spec["id"], provider=relay,
                                   scenario=spec.get("scenario"), receipt=plan["settings"].get("receipt_gated", False))
        end = monotonic()
    drift = any(turn["context_length"] != plan["settings"]["context_length"] or
                turn["placement"] != plan["settings"]["placement"] for turn in relay.turns)
    result = observed | spec | {"status": "finished", "provider": relay.turns, "finished_at": now(),
                                "monotonic_start": begin, "monotonic_end": end, "samples": samples}
    if drift:
        result["error"] = "infrastructure: effective context or placement changed"
    if "operator_views" in result:
        write_json(folder / (spec["id"] + ".operator.json"), result["operator_views"])
    write_json(folder / (spec["id"] + ".result.json"), result)
    print(spec["id"], spec["model"], spec["case"], result.get("error", "finished"), flush=True)
    if result["blocked"] or drift:
        raise ValueError("Review failed trial before continuing")
    if result.get("container_exit_code") in (125, 126, 127):
        raise ValueError("Restore the pinned Docker image or engine before continuing")


def run_campaign(folder, plan, models, preflight_only):
    prior = list(ledger(folder, plan, recover=True))
    reviews_path = folder / "review.json"
    reviews = read_json(reviews_path) if reviews_path.exists() else {}
    reviewed_critical = {row["id"] for row in prior if reviews.get(row["id"], {}).get("critical")}
    for row in prior:
        if row.get("blocked") and not reviews.get(row["id"], {}).get("reason"):
            raise ValueError(f"Review denied attempt {row['id']} before resuming")
    for model in models:
        compatible(folder, plan, model)
    if preflight_only:
        return
    by_tag = {model["tag"]: model for model in models}
    for spec, row in zip(plan["schedule"], prior, strict=True):
        if row["status"] != "unstarted":
            continue
        if reviews_path.exists():
            current = read_json(reviews_path)
            if any(current.get(item["id"], {}).get("critical")
                   for item in plan["schedule"] if item["id"] not in reviewed_critical):
                raise ValueError("Review reported a new critical finding. Audit it before resuming.")
        model = by_tag[spec["model"]]
        if not ollama.installed(model, plan["settings"]["port"]):
            raise ValueError("Model digest changed before trial start")
        run_model_trial(folder, plan, model, spec)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--model", action="append", default=[], metavar="TAG@DIGEST")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--context", type=int, default=16384)
    parser.add_argument("--output-reserve", type=int, default=4096)
    parser.add_argument("--placement", choices=("gpu", "hybrid", "cpu"), default="gpu")
    parser.add_argument("--schedule", choices=("screen", "context", "qualification", "fixtures"), default="screen")
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--top-p", type=float)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--reasoning-effort", choices=("none", "low", "medium", "high"))
    parser.add_argument("--runtime-record", type=Path, help="Local JSON record of operator-selected server settings")
    workflow = parser.add_mutually_exclusive_group()
    workflow.add_argument("--handoff-guidance", action="store_true", help="Use the separate handoff guidance arm")
    workflow.add_argument("--receipt-gated", action="store_true", help="Use structured operator receipts")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inventory", action="store_true")
    mode.add_argument("--resume", action="store_true")
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", args.name):
        parser.error("use letters, digits and hyphens")
    if not 1 <= args.port <= 65535 or not 1 < args.output_reserve < args.context:
        parser.error("expected a local port and an output reserve smaller than context")
    folder = ROOT / ".local-checks" / args.name
    if folder.resolve() != folder:
        parser.error("expected a local evidence directory")
    try:
        if not args.resume:
            folder.mkdir(parents=True)
        with run_lock(folder / "run.lock"):
            inventory = ollama.inventory(args.port)
            if not args.resume:
                write_json(folder / "inventory.json", inventory)
            if not args.inventory:
                campaign(folder, args, inventory)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


def campaign_image(profile, handoff, receipt=False):
    tag = image_tag("G")
    image = image_id(tag)
    if receipt:
        labels = subprocess.check_output([*DOCKER, "image", "inspect", RECEIPT_IMAGE, "--format", LABELS],
                                         text=True).strip()
        if labels != f"{image} {source_inputs(RECEIPT_FILES)}":
            raise ValueError("Rebuild the receipt-gated image for the pinned G image and current sources")
        image = image_id(RECEIPT_IMAGE)
        return image, image if profile == "fixtures" else None
    if handoff:
        tag = HANDOFF_IMAGE
        labels = subprocess.check_output([*DOCKER, "image", "inspect", tag, "--format", HANDOFF_LABELS],
                                          text=True).strip()
        if labels != f"{image} {guidance_inputs()}":
            raise ValueError("Rebuild the handoff image for the pinned G image and guidance")
        image = image_id(tag)
    fixture_base = None
    if profile == "fixtures":
        tag += "-qualification"
        labels = subprocess.check_output([*DOCKER, "image", "inspect", tag,
                                          "--format", LABELS], text=True).strip()
        if labels != f"{image} {fixture_inputs()}":
            raise ValueError("Rebuild the fixture image for the pinned base and current fixture sources")
        fixture_base = image
        image = image_id(tag)
    return image, fixture_base


def campaign(folder, args, inventory):
    models = select_models(args.model, inventory, args.port)
    if not models:
        raise ValueError("Select at least one model by tag and full digest")
    prior = read_json(folder / "plan.json") if args.resume else None
    run_id = prior["run_id"] if prior is not None else uuid4().hex
    receipt = args.receipt_gated
    image, fixture_base = campaign_image(args.schedule, args.handoff_guidance, receipt)
    settings = {"port": args.port, "context_length": args.context,
                "output_reserve": args.output_reserve, "placement": args.placement,
                "schedule": args.schedule, "fixture_base": fixture_base,
                "handoff_guidance": args.handoff_guidance,
                "runtime": read_json(args.runtime_record) if args.runtime_record else None,
                "controls": {key: value for key in ("temperature", "top_p", "seed", "reasoning_effort")
                             if (value := getattr(args, key)) is not None}}
    if receipt:
        settings["receipt_gated"] = True
    inventory_digest = hashlib.sha256((folder / "inventory.json").read_bytes()).hexdigest()
    plan = manifest(run_id, image, models, settings, args.port, inventory_digest)
    if prior is None:
        write_json(folder / "plan.json", plan)
    elif plan != (prior | {"models": [normalized_identity(model) for model in prior.get("models", [])]}):
        raise ValueError("Changed plan; original manifest and attempts retained")
    run_campaign(folder, plan, models, args.preflight_only)


if __name__ == "__main__":
    main()
