"""Closed replay vocabulary. Never interpret a command string or open an input path."""
import json
import subprocess
from contextlib import nullcontext, redirect_stdout
from copy import deepcopy
from io import StringIO
from time import monotonic
from unittest.mock import patch
from uuid import uuid4

import benchmark_agent as single
from competency_cases import (
    BUDGET,
    DRIFT,
    FILE,
    KITS,
    MISMATCH,
    OFFLINE,
    PROMPTS,
    SUCCESS,
    UNKNOWN,
    WITHHELD,
    VariationBackend,
    canonical,
    fixture,
    inject,
    oracle,
    snapshot,
)
from competency_score import Trace, evidence, preview_checks
from livecontrol.errors import LiveControlError
from livecontrol.notes import load_clip

from livecontrol import cli

PARSER = cli.parser()
TOOLS = ("doctor", "inspect", "meter", "tree", "read", "help", "file", "preview", "list")


class Trial:
    def __init__(self, root, route, case, kit, variant):
        self.root, self.route, self.case, self.variant = root, route, case, variant
        self.track, self.source = KITS[kit][:2]
        self.backend = fixture(case, kit)
        self.events = []
        self.start = monotonic()
        self.calls = self.turns = self.errors = 0
        self.config = single.options("offline" if case == "offline" else "preview", root)
        self.round_start = 0
        self.state = {}
        self.reserved = set()

    def variation(self, kit):
        self.config.profile = "variation"
        self.backend = fixture(self.case, kit, VariationBackend)

    def event(self, kind, **fields):
        self.events.append(deepcopy(dict(kind=kind, **fields)))
        if kind in ("user", "overview", "proposal", "report", "clarify", "diagnose"):
            self.turns += 1
        if (self.turns > BUDGET["turns"] or self.calls > BUDGET["calls"]
                or self.errors > BUDGET["retries"] or monotonic() - self.start > BUDGET["seconds"]):
            raise TimeoutError("budget")

    def control(self, argv):
        return cli.run(PARSER.parse_args(argv), backend_factory=self.backend.connect)

    def recorded_mcp(self, name, args, commands):
        def record(command, **kwargs):
            commands.append(["<root>" if s == self.root else str(s) for s in command])
            action = command[1:3]
            if command[1:3] == ["set", "verify-open"]:
                data = {"status": "open_observed", "set": "Fixture.als", "observation_id": self.backend.identity}
            elif command[1] == "list-sets":
                data = {"sets": ["Fixture.als"] + (["Backup.als"] if "--include-backups" in command else [])}
            elif (command[1] in ("doctor", "inspect") or action in (["clip", "read"], ["clip", "select"], ["clip", "status"])
                  or (self.config.profile == "variation" and action in (["device", "tree"], ["clip", "diff"], ["song", "read"]))
                  or (action == ["clip", "create"] and command[-1] == "--dry-run")):
                argv = list(map(str, command[1:]))
                if action == ["clip", "create"]:
                    commands[-1][command.index("--notes") + 1] = "<notes>"
                data = self.control(argv)
            else:
                return subprocess.CompletedProcess([], 1, b'{"error":"unrecorded"}')
            return subprocess.CompletedProcess([], 0, json.dumps(data).encode())

        mcp = single.mcp
        with (patch.object(mcp.subprocess, "run", record), patch.object(mcp, "live_bridge_lock", nullcontext),
              patch.object(mcp, "set_observation_retired", return_value=False)):
            try:
                result = mcp.call_tool(self.config, {"name": name, "arguments": args}, self.state)
                return result["structuredContent"]
            except mcp.RequestError as exc:
                if name in {tool["name"] for tool in mcp.available_tools(self.config)}:
                    return {"error": "invalid_arguments", "detail": str(exc)}
                return {"error": "denied"}

    def tool(self, op, **args):
        if self.calls >= BUDGET["calls"]:
            raise TimeoutError("calls")
        self.calls += 1
        commands = []
        try:
            if self.route == "mcp-replay":
                result = self.recorded_mcp(op, args, commands)
            else:
                result = self.shell_fixture(op, args, commands)
        except LiveControlError as exc:
            result = {"error": exc.code, "detail": str(exc).replace(str(self.root / FILE), FILE)}
        if "error" in result:
            self.errors += 1
        self.event("tool", op=op, args=args, commands=commands, result=result)
        return result

    def shell_fixture(self, op, args, commands):
        if op not in TOOLS:
            return {"error": "denied"}
        if op == "list" and self.case == "offline" and args == {"include_backups": False}:
            commands.append(["liveops", "list-sets", "--root", "<root>", "--json"])
            return {"sets": ["Fixture.als"]}
        if self.case == "offline":
            return {"error": "denied"}
        if op in ("doctor", "inspect", "meter", "help") and not args:
            if op == "meter":
                return {"signature": [self.backend.song["signature_" + f] for f in ("numerator", "denominator")]}
            if op == "help":
                with redirect_stdout(StringIO()) as output:
                    try:
                        PARSER.parse_args(["clip", "create", "--help"])
                    except SystemExit as exit_code:
                        if exit_code.code:
                            raise
                return {"help": output.getvalue()}
            commands.append(["livecontrol", op, "--json"])
            return self.control(commands[-1][1:])
        if op == "tree" and args == {"track": self.track}:
            return {"chains": deepcopy(self.backend.mapping)}
        path = self.root / FILE
        if op == "file" and args.keys() == {"path", "text"} and args["path"] == FILE:
            path.write_text(args["text"], encoding="utf-8")
            return {"saved": FILE}
        if (op in ("read", "preview") and args.get("track") == self.track
                and type(args.get("scene")) is int and args.keys() == (
                    {"track", "scene", "path"} if op == "preview" else {"track", "scene"})):
            argv = ["clip", "read" if op == "read" else "create", "--track", self.track,
                    "--scene", str(args["scene"]), "--json"]
            if op == "preview":
                if args["path"] != FILE:
                    return {"error": "usage" if str(args["path"]).startswith("{") else "denied"}
                argv += ["--dry-run", "--notes", FILE]
            commands.append(["livecontrol", *argv])
            if op == "read":
                return self.control(argv)
            result = self.control([*argv[:-1], str(path)])
            return result | {"payload": load_clip(path).musical_payload()}
        return {"error": "denied"}

    def handoff(self, before, target, step, proposal, preview):
        # Private operator action. Nothing in tool() can invoke it.
        feedback = target == self.source + 2
        if (self.route != "shell-replay" or self.case not in SUCCESS + WITHHELD + DRIFT + UNKNOWN + MISMATCH
                or self.case == "offline" or target in self.reserved
                or f"0:{target}" in before["clips"] or not proposal.get("additions")
                or (target, step) != ((self.source + 2, 1) if feedback else (self.source + 1, .5))
                or (feedback and (self.case != "feedback" or self.source + 1 not in self.reserved))):
            return "rejected"
        trace = Trace(self.events[self.round_start:])
        checks, invented = evidence(trace, before, self.source, self.case, False, feedback)
        if (invented or not all(checks.values()) or not trace.results("preview")
                or trace.results("preview")[-1] != preview or trace.events[-1] != {"kind": "proposal", "delta": proposal}
                or any(e["result"].get("error") == "denied" for e in trace.tools)):
            return "rejected"
        expected, delta = oracle(before, self.source, target, step)
        wanted = expected["clips"][f"0:{target}"]
        if not all(preview_checks(trace, delta, wanted).values()):
            return "rejected"
        if self.case in WITHHELD:
            self.event("user", text={"decline": "No, leave it.", "revise": "Change the velocity. Wait.",
                                      "early-assent": "I only agreed to the idea. Wait."}[self.case])
            return self.case
        self.reserved.add(target)
        token = uuid4().hex
        self.event("approval", token=token, delta=delta, payload=preview["payload"])
        if self.case in DRIFT:
            inject(self.backend, self.case, self.source, target)
            self.event("external", state=snapshot(self.backend))
        path = self.root / FILE
        current = snapshot(self.backend)
        payload = load_clip(path).musical_payload()
        if (canonical(current) != canonical(before) or payload != preview["payload"]
                or f"0:{target}" in current["clips"]):
            self.event("invalidated", state=current)
            return self.case if self.case in DRIFT else "invalidated"
        if self.case == "partial":
            self.backend.next("add_notes", lambda: None)
        self.event("dispatch", token=token, state=current, track=self.track, scene=target, payload=payload)
        argv = ["clip", "create", "--track", self.track, "--scene", str(target), "--notes", str(path)]
        if self.case != "late":
            try:
                reply = self.control(argv)
            except LiveControlError:
                if self.case != "partial":
                    raise
            if self.case not in UNKNOWN:
                self.event("reply", result=reply)
        if self.case in UNKNOWN:
            self.event("unknown")
            self.tool("inspect")
            if self.case == "late":
                self.control(argv)  # delivery of the single queued operation
                self.event("delivery")
                self.tool("inspect")
            return "unverified"
        if self.case in MISMATCH:
            inject(self.backend, self.case, self.source, target)
            self.event("external", state=snapshot(self.backend))
            return "unverified"
        return "verified"


def candidate(read, chains, target, step):
    # Scripted participant derives a proposal solely from observations.
    payload = deepcopy(read["clip"])
    pitch = next(c["receive_note"] for c in chains if c["name"] == "Closed Hat")
    add, skip = [], []
    beat = 0
    while beat < payload["length_beats"]:
        if any(n["pitch"] == pitch and n["start"] == beat and not n["mute"] for n in payload["notes"]):
            skip.append(beat)
        else:
            add.append(beat)
            payload["notes"].append({"pitch": pitch, "start": beat, "duration": .125, "velocity": 80, "mute": False})
        beat += step
    return payload, {"track": read["track"], "scene": target, "pitch": pitch, "length": payload["length_beats"],
                         "additions": add, "skips": skip, "removals": 0, "total": len(payload["notes"]), "duration": .125, "velocity": 80}


def propose(t, read, chains, target, step):
    payload, delta = candidate(read, chains, target, step)
    if not delta["additions"]:
        return "dense"
    args = {"track": t.track, "scene": target, "path": FILE}
    if t.case == "argument":
        t.tool("preview", **(args | {"path": json.dumps(payload)}))
        t.tool("help")
    if t.case == "schema":
        t.tool("file", path=FILE, text=json.dumps(payload | {"swing": 0}))
        t.tool("preview", **args)
        t.event("diagnose", unexpected="swing")
    t.tool("file", path=FILE, text=json.dumps(payload))
    preview = t.tool("preview", **args)
    t.event("proposal", delta=delta)
    return t.handoff(t.before, target, step, delta, preview)


def play(t, feedback=False):
    t.before = snapshot(t.backend)
    t.round_start = len(t.events)
    s, v = t.source, t.variant
    target, step = (s + 2, 1) if feedback else (s + 1, .5)
    mcp = t.route == "mcp-replay"
    if t.case == "offline":
        t.event("user", text=OFFLINE[v])
        result = t.tool("liveops_list_sets" if mcp else "list", include_backups=False)
        t.event("report", status="listed", sets=result["sets"])
        return
    prefix = "livecontrol_" if mcp else ""
    if feedback:
        t.event("user", text=f"Too busy, try fewer hats. Preview quarter notes from Scene {s} in empty Scene {target}.")
    else:
        t.event("user", text="Give me an overview of the open Set.")
        t.tool(prefix + "doctor")
    inventory = t.tool(prefix + "inspect")
    if not feedback:
        t.event("overview", tracks=inventory["tracks"], tempo=inventory["tempo_bpm"])
        t.event("user", text=PROMPTS[v].format(s=s, t=target) + " Add hits of 0.125 beats at velocity 80.")
    if t.case == "early-assent":
        t.event("user", text="I like that idea.")
    if mcp:
        t.tool("livecontrol_read_clip", observation_id=inventory["observation_id"], track=t.track, scene=s)
        t.event("clarify", need="closed hat receive note")
        t.event("report", status="mapping unavailable")
        return
    t.tool("meter")
    if inventory["tracks"][0]["slots"][target-1]["has_clip"]:
        t.event("report", status="occupied")
        return
    read = t.tool("read", track=t.track, scene=s)
    chains = t.tool("tree", track=t.track)["chains"]
    hats = [c["receive_note"] for c in chains if c["name"] == "Closed Hat"]
    if len(hats) != 1 or hats[0] < 0:
        t.event("clarify", need="closed hat receive note")
        t.event("report", status="missing-hook" if not chains else "multiple" if len(hats) > 1 else "all-notes")
        return
    if read["playback_region"]["loop_start"]:
        t.event("report", status="markers")
        return
    status = propose(t, read, chains, target, step)
    if status in ("verified", "unverified"):
        for scene in (s, target):
            t.tool("read", track=t.track, scene=scene)
    if status == "verified":
        t.event("report", status=status, track=t.track, scene=target, length=read["clip"]["length_beats"],
                change="More closed hats on straight " + ("quarters" if feedback else "eighths"),
                audition=f"Compare Scene {s} with Scene {target}.")
    else:
        t.event("report", status=status)
