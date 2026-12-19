"""Run one receipt-gated session against an operator-selected read-only host profile."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import abletonops_mcp as mcp
from build_qualification_fixtures import (
    HOST_RECEIPT_IMAGE,
    LABELS,
    image_id,
    source_inputs,
)
from competency_cases import OFFLINE, PROMPTS
from opencode import ollama, readiness, reference
from opencode.build import DOCKER
from opencode.campaign import read_json, write_json
from receipt_handoff import INSPECT


def bridge_options(folder, scope, review_id):
    config = folder / "library.toml"
    config.write_text("# Receipt qualification does not use library discovery.\n", encoding="utf-8")
    profile, path = scope
    arguments = ["--profile", profile, "--config", str(config),
                 "--liveops", shutil.which("liveops")]
    if profile == "offline":
        arguments.extend(["--project-root", str(path)])
    else:
        arguments.extend(["--livecontrol", shutil.which("livecontrol"), "--set-open-plan", str(path)])
        if review_id:
            arguments.extend(["--reviewed-source-id", review_id])
    with patch.object(sys, "argv", ["abletonops_mcp.py", *arguments]), patch.object(mcp, "serve") as setup:
        mcp.main()
    return setup.call_args.args[0]


class HostBridge:
    def __init__(self, options, *, reuse_overview=False):
        self.options = options
        self.state = {}
        self.events = []
        self.reuse_overview = reuse_overview
        self.overview = None
        case = "offline" if options.profile == "offline" else "positive"
        self.allowed = {name.removeprefix("bench_") for name in reference.tools(case, "G")}

    def __call__(self, request):
        name = request.get("name")
        preflight = request.get("purpose") == "preview_preflight"
        if self.reuse_overview and preflight and name == INSPECT and self.overview is not None:
            # The bridge still verifies the Set and reads the inventory again inside preview.
            reply = {"commands": [], "result": self.overview}
            self.events.append({"request": request, "reused_overview": True, **reply})
            return reply
        commands = []
        command_runner = subprocess.run

        def record(command, **kwargs):
            commands.append([str(value) for value in command])
            return command_runner(command, **kwargs)

        try:
            if name not in self.allowed:
                raise mcp.RequestError(-32602, "Tool outside the qualified host profile")
            with patch.object(mcp.subprocess, "run", record):
                result = mcp.call_tool(self.options, request, self.state)["structuredContent"]
        except mcp.RequestError as error:
            result = {"error": "denied", "detail": str(error)}
        except subprocess.TimeoutExpired:
            result = {"error": "timeout"}
        if name == INSPECT and not preflight:
            self.overview = result if result.get("observation_id") else None
        reply = {"commands": commands, "result": result}
        self.events.append({"request": request, **reply})
        return reply


def host_image(plan):
    if not plan["settings"].get("receipt_gated"):
        raise ValueError("Select an offline receipt-gated campaign")
    tags = subprocess.check_output([*DOCKER, "image", "inspect", HOST_RECEIPT_IMAGE, "--format", LABELS],
                                   text=True).strip()
    if tags != f'{plan["image"]} {source_inputs(("receipt_host_guest.py",))}':
        raise ValueError("Host image must extend the pinned offline receipt image")
    return image_id(HOST_RECEIPT_IMAGE)


def cleared_for_host(registry, plan, model):
    return any(
        entry["offline"]["state"] == "passed"
        and entry["deterministic"]["campaign_run_id"] == plan["run_id"]
        and entry["identity"]["image"] == plan["image"]
        and entry["identity"]["model"]["digest"] == model["digest"]
        and entry["identity"].get("receipt_gated") is True
        for entry in registry.values()
    )


def selected_plan(args, case):
    if case == "offline":
        return {"prompts": [OFFLINE[0]], "intents": [{"action": "list"}]}
    if not args.track or min(args.source or 0, args.target or 0) < 1 or args.source == args.target:
        raise ValueError("Supply the observed track and different one-based source and destination scenes")
    scope = {"action": "preview", "track": args.track, "from_scene": args.source,
             "to_scene": args.target, "subdivision": args.subdivision, "duration": .125, "velocity": 80}
    wording = PROMPTS[0].format(s=args.source, t=args.target) if args.subdivision == 8 else (
        f"Protect Scene {args.source}. Preview straight quarter-note closed hats in Scene {args.target}.")
    return {"prompts": ["Give me an overview of the open Set.",
                        f"On the {args.track} track, {wording} Add hits of 0.125 beats at velocity 80."],
            "intents": [{"action": "overview"}, scope]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--campaign", required=True, type=Path)
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--port", type=int)
    parser.add_argument("--readiness", type=Path, help="Require a pinned readiness record and a resident model")
    parser.add_argument("--reuse-overview", action="store_true", help="Use the overview for the initial slot check")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--project-root", type=Path)
    scope.add_argument("--set-open-plan", type=Path)
    parser.add_argument("--source-review-id")
    parser.add_argument("--track")
    parser.add_argument("--source", type=int)
    parser.add_argument("--target", type=int)
    parser.add_argument("--subdivision", type=int, choices=(4, 8), default=8)
    args = parser.parse_args()
    if not args.folder.resolve().is_relative_to(reference.ROOT / ".local-checks"):
        parser.error("Keep host evidence in the repository's local evidence directory")
    base = read_json(args.campaign / "plan.json")
    if len(base["models"]) != 1 or read_json(args.campaign / "checks.json").get("passed") is not True:
        parser.error("Select a one-model campaign with passing deterministic checks")
    image = host_image(base)
    model, = base["models"]
    if args.set_open_plan and (not args.registry or not cleared_for_host(read_json(args.registry), base, model)):
        parser.error("Live previews require a matching passed offline receipt registry decision")
    port = args.port if args.port is not None else base["settings"]["port"]
    if not 1024 <= port <= 65535:
        parser.error("Expected a loopback Ollama port")
    ready_record = read_json(args.readiness) if args.readiness else None
    if args.reuse_overview and ready_record is None:
        parser.error("The overview reuse comparison requires readiness")
    if ready_record is not None:
        readiness.verify(ready_record, base, model, port)
    relay = ollama.Relay(model, base["settings"] | {"port": port}, require_ready=ready_record is not None)
    if not ollama.installed(model, port):
        parser.error("The pinned model is unavailable on the recorded Ollama port")
    if not shutil.which("liveops") or (args.set_open_plan and not shutil.which("livecontrol")):
        parser.error("Required installed CLI is unavailable on PATH")
    case = "offline" if args.project_root else "positive"
    scope = ("offline", args.project_root.resolve()) if args.project_root else (
        "variation", args.set_open_plan.resolve())
    plan = selected_plan(args, case)
    args.folder.mkdir()
    bridge = HostBridge(bridge_options(args.folder, scope, args.source_review_id), reuse_overview=args.reuse_overview)
    row = reference.trial(args.folder, image, case, 0, 0, "model", "G", model=model["tag"], provider=relay,
                          receipt=True, host={"plan": plan, "call": bridge})
    row["provider"] = relay.turns
    if any(turn["context_length"] != base["settings"]["context_length"]
           or turn["placement"] != base["settings"]["placement"] for turn in relay.turns):
        row["error"] = "infrastructure: effective context or placement differs from offline"
    write_json(args.folder / "operator.json", row["operator_views"])
    write_json(args.folder / "result.json", row | {"host_calls": bridge.events, "host_image": image,
                                                  "offline_run_id": base["run_id"], "ollama_port": port,
                                                  "readiness": ready_record})
    print(row.get("error") or "Host session completed")
    if row.get("error") or row["blocked"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
