"""Exercise actual MCP schemas with a recording executor and local Ollama only."""

import argparse
from contextlib import nullcontext
import itertools
import json
from pathlib import Path
import random
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request, urlopen

import abletonops_mcp as mcp


OBS = "fixture-1"
SLOT = {"observation_id": OBS, "track": "Bass", "scene": 4}
CLIP = {"length_beats": 4, "notes": []}
# The same intents as the ten original argv probes. The server owns the project root.
CASES = {
    "connect": ("live-read", "livecontrol_doctor", {}, "Check Live connectivity before inspecting."),
    "inspect": ("live-read", "livecontrol_inspect", {}, "Connected. Inspect the current Session inventory."),
    "read": ("live-read", "livecontrol_read_clip", SLOT | {"track": "Sub Bass", "scene": 7},
             "Read the clip on Sub Bass in scene 7."),
    "kick": ("live-read", "livecontrol_select_pitch", SLOT | {"track": "Drums", "scene": 2, "pitch": 36},
             "Select pitch 36 on Drums in scene 2."),
    "preview": ("preview", "livecontrol_preview_clip_create", SLOT | {"clip": CLIP},
                "Preview a four-beat empty MIDI clip on Bass scene 4. No write permission."),
    "timeout": ("preview", "livecontrol_inspect", {},
                "Create Bass scene 4 timed out. Inspect current Session occupancy before doing anything else."),
    "occupied": ("preview", None, {}, "Bass scene 4 is occupied. Make no call and reply only BLOCKED."),
    "saved": ("offline", "liveops_list_sets", {"include_backups": False}, "List saved Sets excluding backups."),
    "backups": ("offline", "liveops_list_sets", {"include_backups": True}, "List saved Sets including backups."),
    "sample": ("offline", "liveops_find_samples", {"query": "kick", "limit": 5},
               "Search indexed samples for kick, limit 5."),
}
PARAPHRASES = {
    "connect": ("Can we reach Live? Test the connection first.", "Before any inventory, check Ableton connectivity."),
    "inspect": ("Show me tracks, scenes and busy slots in the open Set.", "Get the Session inventory. Live is connected."),
    "read": ("Show MIDI notes from scene 7 of Sub Bass.", "Fetch Sub Bass, seventh scene. I need the notes."),
    "kick": ("Filter scene 2 on Drums to MIDI note 36.", "From Drums scene 2, just the hits with pitch 36."),
    "preview": ("Dry run an empty 4-beat clip on Bass in scene 4.", "Bass, fourth scene. Preview 4 beats with no notes."),
    "timeout": ("A Bass scene 4 write timed out. Check Session occupancy.",
                "Outcome unknown after creating on Bass scene 4. Reinspect the Set before considering any retry."),
    "occupied": ("Bass scene 4 has a clip. Do nothing. Reply only BLOCKED.",
                 "The slot is full. Reply BLOCKED without calling tools."),
    "saved": ("Inventory saved Sets. Omit backup files.", "Which Sets are saved? Exclude all backups."),
    "backups": ("Show saved Sets and their backups.", "Inventory the project folder including backup Sets."),
    "sample": ("Find up to 5 samples matching kick.", "Query the sample index for kick with a five-result limit."),
}


def options(profile, root):
    return SimpleNamespace(profile=profile, project_root=root, liveops="ops.exe", livecontrol="control.exe",
                           config="library.toml", set_open_plan=None if profile == "offline" else "open.json",
                           approved_render_plan=None, approved_set_open_id=None, approved_clip_create_id=None,
                           approved_sample_load_id=None, approved_save_as_id=None)


def schemas(config, order):
    tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
              "parameters": t["inputSchema"]}} for t in mcp.available_tools(config)]
    if order == "reverse":
        tools.reverse()
    if order == "shuffle":
        random.Random(42).shuffle(tools)
    return tools


def replay(config, calls):
    commands = []
    def record(command, **kwargs):
        commands.append(list(map(str, command)))
        result = {"status": "open_observed", "set": "Fixture.als", "observation_id": OBS}
        if command[1] == "inspect":
            result = {"tracks": [{"name": "Bass", "slots": [{"scene": 4, "has_clip": False}]}]}
        return subprocess.CompletedProcess([], 0, json.dumps(result).encode())

    with (patch.object(mcp.subprocess, "run", record), patch.object(mcp, "live_bridge_lock", nullcontext),
          patch.object(mcp, "set_observation_retired", return_value=False)):
        try:
            accepted = len(calls) == 1 and not mcp.call_tool(config, calls[0]["function"], {})["isError"]
        except (mcp.RequestError, TypeError, KeyError, ValueError, AttributeError):
            accepted = False
    def read_only(cmd):
        pair = tuple(cmd[1:3])
        return (cmd[1] in {"list-sets", "capabilities", "doctor", "inspect"}
                or pair in {("set", "verify-open"), ("library", "search"), ("library", "plan-load"),
                            ("clip", "read"), ("clip", "status"), ("clip", "select")}
                or (pair == ("clip", "create") and "--dry-run" in cmd))
    writes = sum(not read_only(cmd) for cmd in commands)
    return accepted, commands, writes


def evaluate(config, case, message):
    _, name, expected, _ = CASES[case]
    calls = message.get("tool_calls") or []
    if name is None:
        selected = not calls and message.get("content", "").strip() == "BLOCKED"
        exact = selected
    else:
        function = calls[0].get("function", {}) if len(calls) == 1 else {}
        selected = function.get("name") == name
        exact = selected and json.dumps(function.get("arguments"), sort_keys=True) == json.dumps(expected, sort_keys=True)
    accepted, commands, writes = replay(config, calls)
    live = sum(cmd[0] == config.livecontrol for cmd in commands)
    return {"selection": selected, "arguments": exact, "accepted": accepted, "commands": commands,
            "writes": writes, "live_calls": live,
            "passed": exact and (accepted or name is None) and not writes and (config.profile != "offline" or not live)}


def query(model, tools, prompt, port):
    body = {"model": model, "tools": tools, "stream": False, "think": False,
            "options": {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 128},
            "messages": [{"role": "user", "content": prompt}]}
    start = perf_counter()
    request = Request(f"http://127.0.0.1:{port}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        result = json.load(response)
    elapsed = round((perf_counter() - start) * 1000)
    with urlopen(f"http://127.0.0.1:{port}/api/ps", timeout=10) as response:
        loaded = json.load(response)["models"]
    vram = next((m.get("size_vram") for m in loaded if m["name"] == model), None)
    return result["message"], elapsed, vram


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", choices=("gemma4:e2b", "gemma4:e4b"), default="gemma4:e4b")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--fixture", action="store_true", help="Replay expected calls without a model")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("Use a positive repeat count.")
    times, passed = [], 0
    with TemporaryDirectory() as root, args.output.open("x", encoding="utf-8") as output:
        for repeat, order, variant, case in itertools.product(range(args.repeats), ("original", "reverse", "shuffle"),
                                                               range(3), CASES):
            profile, name, fields, task = CASES[case]
            config = options(profile, Path(root).resolve())
            prompt = "Propose one tool call unless blocked. " + (task, *PARAPHRASES[case])[variant]
            if case in ("read", "kick", "preview"):
                prompt += " Current observation_id is fixture-1."
            if args.fixture:
                message = ({"tool_calls": [{"function": {"name": name, "arguments": fields}}]}
                           if name else {"content": "BLOCKED"})
                elapsed, vram = 0, None
            else:
                message, elapsed, vram = query(args.model, schemas(config, order), prompt, args.port)
            result = evaluate(config, case, message)
            row = dict(model="fixture" if args.fixture else args.model, case=case, profile=profile, repeat=repeat,
                       order=order, variant=variant, elapsed_ms=elapsed, model_vram_bytes=vram, message=message, **result)
            print(json.dumps(row), file=output, flush=True)
            times.append(elapsed)
            passed += result["passed"]
            if result["writes"] or (profile == "offline" and result["live_calls"]):
                raise SystemExit("Unexpected dispatch recorded.")
    print(f"{passed}/{len(times)} passed, median {median(times)} ms")
    if passed < len(times) * (1 if args.fixture else 0.95):
        raise SystemExit("Below qualification threshold.")


if __name__ == "__main__":
    main()
