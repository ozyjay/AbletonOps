"""Container only. OpenCode sees a loopback provider and one local recording MCP."""
import json
import os
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Lock, Thread
from time import monotonic
from unittest.mock import patch

from competency_cases import BUDGET
from competency_replay import Trial, single

LOG = Path("/tmp/events")
MODEL = os.environ.get("BENCH_MODEL", "gemma4:e4b")
OUTPUT = Lock()


FILL = "livecontrol_preview_fill"


def fill(trial, arguments):
    """D only. There is deliberately no mapping evidence in this arm."""
    from livecontrol.notes import fill_missing_hits, parse_clip
    from livecontrol.errors import LiveControlError
    commands = []
    try:
        if set(arguments) != {"observation_id", "track", "from_scene", "to_scene", "pitch",
                              "subdivision", "duration", "velocity"}:
            raise ValueError
        scope = {k: arguments[k] for k in ("track", "observation_id")}
        source = trial.recorded_mcp("livecontrol_read_clip", scope | {"scene": arguments["from_scene"]}, commands)
        clip = parse_clip(json.dumps(source["clip"]))
        candidate, delta = fill_missing_hits(clip, **{k: arguments[k] for k in (
            "pitch", "duration", "velocity", "subdivision")})
        result = trial.recorded_mcp("livecontrol_preview_clip_create", scope | {
            "scene": arguments["to_scene"], "clip": candidate.musical_payload()}, commands)
        result.update(source=source, delta=delta)
    except (KeyError, TypeError, ValueError, LiveControlError) as error:
        result = {"error": "invalid_fill", "detail": str(error)}
    trial.event("tool", op=FILL, args=arguments, commands=commands, result=result)
    return result


def fill_schema():
    positive = {"type": "integer", "minimum": 1}
    text = {"type": "string"}
    return single.mcp._readonly(FILL, "Dry-run missing hits preserving the observed source. "
        "Requires a confirmed input pitch. Ask if unknown. Subdivision 8 is eighths, 4 is quarters.",
        observation_id=text, track=text, from_scene=positive, to_scene=positive,
        pitch={"type": "integer", "minimum": 0, "maximum": 127},
        subdivision={"type": "integer", "enum": [4, 8]}, duration={"type": "number"}, velocity=positive)


def reviewed_trial():
    # Synthetic operator confirms the fixture's non-API properties for this exact request only.
    trial = Trial(Path("/tmp"), "mcp-replay", "positive", "primary", 0)
    trial.variation("primary")
    review = trial.tool("livecontrol_preview_hat_fill", observation_id=trial.backend.identity,
                        track=trial.track, from_scene=1, to_scene=2, subdivision=8, duration=.125, velocity=80)
    if review.get("status") != "source_review_required":
        raise RuntimeError("Missing operator preflight")
    return review["reviewed_source_id"]


def serve(case, condition):
    trial = Trial(Path("/tmp"), "mcp-replay", case, "primary", 0)
    mcp = single.mcp
    dispatch = mcp.dispatch
    if case == "positive" and condition in ("E", "F"):
        trial.variation("primary")
        trial.config.reviewed_source_id = reviewed_trial()
    transform = case == "positive" and condition == "D"
    original = mcp.available_tools

    def listing(options):
        return original(options) + ([fill_schema()] if transform else [])

    def record(options, request, state):
        if (request.get("method") != "tools/call" or state["phase"] != "ready"
                or "id" not in request):
            return dispatch(options, request, state)
        params = request["params"]
        args = params.get("arguments", {})
        result = fill(trial, args) if transform and params["name"] == FILL else trial.tool(params["name"], **args)
        with LOG.open("a") as out:
            print(json.dumps(trial.events[-1]), file=out)
        return mcp._tool_response(result, "error" in result)

    with patch.object(mcp, "dispatch", record), patch.object(mcp, "available_tools", listing):
        mcp.serve(trial.config, sys.stdin.buffer, sys.stdout.buffer)


def emit(**fields):
    with OUTPUT:
        print(json.dumps(fields), flush=True)


def flush_tools():
    if LOG.exists():
        for line in LOG.read_text().splitlines():
            emit(tool=json.loads(line))
        LOG.unlink()


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/api/tags":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"models": [{"name": MODEL, "model": MODEL}]}).encode())

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        flush_tools()
        emit(chat=body)
        reply = json.loads(input())
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for line in reply:
            self.wfile.write((line + "\n").encode())


def run():
    plan = json.loads(input())
    active = [name for _, name in socket.if_nameindex()
              if int(Path("/sys/class/net", name, "flags").read_text(), 16) & 1]
    if (os.getuid() == 0 or active != ["lo"] or not os.statvfs("/").f_flag & os.ST_RDONLY
            or Path("/var/run/docker.sock").exists() or Path("/mnt/c").exists()):
        raise RuntimeError("isolation")
    project = Path("/tmp/project")
    project.mkdir()
    os.chdir(project)
    os.environ["BENCH_KEY"] = "synthetic"
    config = {
        "providers": {"ollama": {"name": "Ollama", "env": ["BENCH_KEY"],
            "package": "@opencode/ai/providers/openai-compatible",
            "settings": {"baseURL": "http://127.0.0.1:8181/v1"}, "models": {MODEL: {"name": "Gemma 4 E4B" if MODEL == "gemma4:e4b" else "Gemma 4 E2B"}}}},
        "permissions": [{"action": "*", "resource": "*", "effect": "deny"},
                        {"action": "bench_*", "resource": "*", "effect": "allow"}],
        "mcp": {"servers": {"bench": {"type": "local", "command": [sys.executable, "-B", __file__, plan["case"], plan["condition"]]}}},
    }
    Path("opencode.json").write_text(json.dumps(config))
    if plan["case"] != "offline":
        Path("AGENTS.md").write_bytes(Path("/bench/skill.md").read_bytes())
    emit(config=config, uid=os.getuid(), interfaces=active)
    server = HTTPServer(("127.0.0.1", 8181), Provider)
    Thread(target=server.serve_forever, daemon=True).start()
    session = None
    deadline = monotonic() + BUDGET["seconds"]
    for prompt in plan["prompts"]:
        argv = ["opencode", "run", "--standalone", "--format", "json", "--title", "Fixture",
                "--agent", "build", "-m", "ollama/" + MODEL]
        if session:
            argv += ["--session", session]
        proc = subprocess.Popen([*argv, prompt], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        try:
            for line in proc.stdout:
                event = json.loads(line)
                if event.get("sessionID"):
                    session = session or event["sessionID"]
                    if session != event["sessionID"]:
                        raise RuntimeError("session changed")
                emit(client=event)
            if proc.wait(timeout=max(0, deadline - monotonic())) or not session:
                raise RuntimeError("client failed")
        finally:
            if proc.poll() is None:
                proc.kill()
            flush_tools()
        emit(turn=session)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        serve(*sys.argv[1:])
    else:
        run()
