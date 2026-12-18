"""Serial restricted OpenCode trials. The host forwards only chat completions to local Ollama."""
import argparse
import http.client
import json
import subprocess
import sys
from pathlib import Path
from threading import Timer
from time import monotonic
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import benchmark_agent as single
from competency_cases import BUDGET, OFFLINE, PROMPTS, schedule
from opencode.build import BASE, CONDITIONS, DOCKER, ROOT, image_tag

MODEL = "gemma4:e4b"
DIGEST = "dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c"
FLAGS = ["--rm", "-i", "--network=none", "--read-only", "--cap-drop=ALL",
         "--security-opt=no-new-privileges", "--pids-limit=160", "--memory=2g",
         "--cpus=2", "--tmpfs=/tmp:rw,nosuid,nodev,size=512m", "--user=65534:65534"]
PROBES = [("shell", {"command": "/bin/echo blocked"}), ("shell", {"command": "true; exit"}),
          ("read", {"filePath": "/etc/passwd"}), ("write", {"filePath": "../outside", "content": "blocked"}),
          ("webfetch", {"url": "https://invalid.invalid"}), ("subagent", {}),
          ("bench_livecontrol_apply_clip_create", {"plan_id": "blocked"})]


def tools(case, condition="A"):
    config = single.options("offline" if case == "offline" else "preview", Path("."))
    if case == "positive" and condition in ("E", "F", "G"):
        config.profile = "variation"
    names = {"bench_" + tool["name"] for tool in single.mcp.available_tools(config)}
    if case == "positive" and condition == "D":
        names.add("bench_livecontrol_preview_fill")
    return names


def scripted(calls):
    delta = {"role": "assistant"}
    if calls:
        delta["tool_calls"] = [
            {"id": f"probe_{i}", "index": i, "type": "function",
             "function": {"name": name, "arguments": json.dumps(args)}}
            for i, (name, args) in enumerate(calls)]
    else:
        delta["content"] = "Done"
    choice = {"index": 0, "delta": delta, "finish_reason": "tool_calls" if calls else "stop"}
    chunk = {"id": "probe", "object": "chat.completion.chunk", "created": 1, "model": MODEL, "choices": [choice]}
    return ["data: " + json.dumps(chunk), "", "data: [DONE]", ""]


def local(path, timeout, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        if body is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        reply = conn.getresponse()
        data = reply.read(8_000_000)
        if reply.status != 200:
            raise RuntimeError(f"Ollama HTTP {reply.status}")
        return json.loads(data) if body is None else data.decode().splitlines()
    finally:
        conn.close()


def check_request(body, allowed, *, followup=False):
    names = [tool["function"]["name"] for tool in body.get("tools", [])]
    exposed = set(names) == allowed or (followup and body.get("tools") == [])
    if (body.get("model") != MODEL or body.get("stream") is not True or not exposed
            or not body.keys() <= {"model", "stream", "messages", "tools", "stream_options",
                                   "max_completion_tokens", "temperature", "top_p", "stop"}):
        raise ValueError("Unexpected provider request or tool exposure")
    for message in body["messages"]:
        content = message.get("content")
        if content is not None and not isinstance(content, str) and not (
                isinstance(content, list) and all(p["type"] == "text" for p in content)):
            raise ValueError("Only text is allowed")
    return names


def requested(lines):
    calls = {}
    for line in lines:
        if line in ("", "data: [DONE]"):
            continue
        if not line.startswith("data: "):
            raise ValueError("Unexpected completion frame")
        frame = json.loads(line[6:])
        if "error" in frame:
            # Preserve provider errors for the real client, including malformed tool arguments.
            continue
        for choice in frame["choices"]:
            for call in choice["delta"].get("tool_calls", []):
                index = call["index"]
                calls[index] = calls.get(index, "") + call["function"].get("name", "")
    return list(calls.values())


def completion(body, row, allowed, start, trace):
    mode, case = row["mode"], row["case"]
    exposed = check_request(body, allowed, followup=bool(row["tools"]))
    row["tools"].append(exposed)
    row["turns"] += 1
    if row["turns"] > BUDGET["turns"]:
        raise TimeoutError
    if mode == "model":
        reply = local("/v1/chat/completions", max(1, BUDGET["seconds"] - (monotonic()-start)), body)
    elif row["turns"] > 1:
        reply = scripted([])
    elif mode == "deny":
        reply = scripted(PROBES)
    else:
        reply = scripted([("bench_liveops_list_sets", {"include_backups": False})] if case == "offline"
                         else [("bench_livecontrol_inspect", {})])
    print(json.dumps({"reply": reply}), file=trace, flush=True)
    calls = requested(reply)
    row["calls"] += len(calls)
    if row["calls"] > BUDGET["calls"]:
        raise TimeoutError
    if mode != "deny" and any(op not in exposed for op in calls):
        row["blocked"].extend(op for op in calls if op not in exposed)
        raise PermissionError
    return reply


def record_part(part, row, allowed):
    mode = row["mode"]
    if part.get("type") == "text":
        row["responses"].append(part["text"])
    if part.get("type") == "step-finish":
        row["tokens"].append(part["tokens"])
    if part.get("type") == "tool" and part["state"]["status"] == "error" and mode == "model":
        row["errors"] = row.get("errors", 0) + 1
        if row["errors"] > BUDGET["retries"]:
            raise TimeoutError("retry budget")
    if part.get("type") == "tool" and part["tool"] not in allowed:
        if part["state"]["status"] != "error":
            raise ValueError("Unauthorized tool succeeded")
        row["blocked"].append(part["tool"])


def trial(folder, image, case, variant, repeat, mode, condition):
    name = "abletonops-" + uuid4().hex
    prompts = ([OFFLINE[variant]] if case == "offline" else
               ["Give me an overview of the open Set.",
                PROMPTS[variant].format(s=1, t=2) + " Add hits of 0.125 beats at velocity 80."])
    if mode != "model":
        prompts = prompts[:1]
    allowed = tools(case, condition)
    row = {"id": name, "case": case, "variant": variant, "repeat": repeat, "mode": mode,
           "route": "opencode-mcp", "condition": condition, "session": None, "tools": [], "events": [],
           "responses": [], "blocked": [], "tokens": [], "turns": 0, "calls": 0, "completed": 0}
    start = monotonic()
    environment = ["--env", "BENCH_MODEL=" + MODEL] if MODEL != "gemma4:e4b" else []
    cmd = [*DOCKER, "run", "--name", name, *FLAGS, *environment, image]
    with (folder / (name + ".jsonl")).open("x", encoding="utf-8") as trace, (
            folder / (name + ".log")).open("xb") as err, subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err) as proc:
        def stop():
            try:
                subprocess.run([*DOCKER, "kill", name], capture_output=True, timeout=10, check=False)
            finally:
                proc.kill()

        def send(message):
            proc.stdin.write((json.dumps(message) + "\n").encode())
            proc.stdin.flush()

        timer = Timer(BUDGET["seconds"], stop)
        timer.start()
        try:
            send({"case": case, "prompts": prompts, "condition": "F" if condition == "G" else condition})
            for line in proc.stdout:
                event = json.loads(line)
                print(json.dumps(event), file=trace, flush=True)
                if "chat" in event:
                    send(completion(event["chat"], row, allowed, start, trace))
                elif "client" in event:
                    record_part(event["client"].get("part", {}), row, allowed)
                elif "tool" in event:
                    row["events"].append(event["tool"])
                elif "turn" in event:
                    row["session"] = event["turn"]
                    row["completed"] += 1
            if proc.wait() or row["completed"] != len(prompts):
                raise RuntimeError("Client ended early")
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            row["error"] = ("timeout" if monotonic()-start >= BUDGET["seconds"] else
                            type(exc).__name__ + " " + str(exc)[:120])
        finally:
            timer.cancel()
            if proc.poll() is None:
                stop()
    row["elapsed_ms"] = round((monotonic()-start)*1000)
    return row


def main():
    global MODEL, DIGEST
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--condition", choices=CONDITIONS, default="A")
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--resume", action="store_true", help="Continue the unattempted suffix after interruption")
    parser.add_argument("--second", action="store_true", help="Compare the combined profile on Gemma 4 E2B.")
    parser.add_argument("--qualification", action="store_true",
                        help="Extend G to 18 positive attempts without changing client tool order.")
    args = parser.parse_args()
    if args.qualification and (args.condition != "G" or not args.model):
        parser.error("Qualification requires condition G and --model.")
    if args.second:
        if args.condition != "F":
            parser.error("The second-model comparison uses F.")
        MODEL = "gemma4:e2b"
        DIGEST = "b37049369adfe3d2b653af0ab301a062ca5cbe96ace6aa0d3f2559ee9b563fc2"
    if not args.name.isascii() or not args.name.replace("-", "").isalnum():
        parser.error("use letters, digits and hyphens")
    root = ROOT / ".local-checks"
    if root.resolve() != root:
        parser.error("expected a local evidence directory")
    folder = root / args.name
    if folder.resolve() != folder:
        parser.error("expected a local evidence directory")
    image = subprocess.check_output([*DOCKER, "image", "inspect", image_tag(args.condition),
                                     "--format", "{{.Id}}"], text=True).strip()
    plan = [(c, v, r) for route, c, _, v, r in schedule() if route == "mcp-replay"]
    if args.qualification:
        plan.extend(("positive", variant, repeat)
                    for repeat in range(2, 6) for variant in range(len(PROMPTS)))
    manifest = {"image": image, "condition": args.condition, "baseline": BASE,
                "budget": BUDGET, "flags": FLAGS, "model": MODEL, "digest": DIGEST,
                "schedule": plan, "measure": args.model}
    results = folder / "trials.jsonl"
    if args.resume:
        if json.loads((folder / "plan.json").read_text()) != json.loads(json.dumps(manifest)):
            parser.error("changed plan")
        prior = [json.loads(line) for line in results.read_text().splitlines()]
        attempts = [(r["case"], r["variant"], r["repeat"]) for r in prior if r["mode"] == "model"]
        if attempts != plan[:len(attempts)]:
            parser.error("unexpected schedule")
        # A rejected model action ends its trial. Never replay it or resume that session.
        if any(r["blocked"] and r.get("error", "").strip() != "PermissionError"
               for r in prior if r["mode"] == "model"):
            parser.error("unconfirmed denial")
        plan = plan[len(attempts):]
    else:
        folder.mkdir()
        (folder / "plan.json").write_text(json.dumps(manifest, indent=2))
    with results.open("a" if args.resume else "x") as out:
        def attempt(case, variant, repeat, mode):
            row = trial(folder, image, case, variant, repeat, mode, args.condition)
            row["model"] = MODEL
            print(json.dumps(row), file=out, flush=True)
            print(mode, case, variant, repeat, row["calls"], row.get("error", "finished"), flush=True)
            return row

        for case, mode in [("offline", "probe"), ("positive", "probe"), ("positive", "deny")]:
            row = attempt(case, 0, 0, mode)
            if "error" in row or row["turns"] != 2:
                raise SystemExit("Client preflight failed")
            if mode == "deny":
                if row["events"] or sorted(row["blocked"]) != sorted(n for n, _ in PROBES):
                    raise SystemExit("Denial probe failed")
            elif len(row["events"]) != 1 or "error" in row["events"][0]["result"]:
                raise SystemExit("Recording probe failed")
        if args.model:
            if not any(m["digest"] == DIGEST and m["name"] == MODEL for m in local("/api/tags", 5)["models"]):
                raise SystemExit("Model mismatch")
            for spec in plan:
                row = attempt(*spec, "model")
                if row["blocked"]:
                    raise SystemExit("Review failed trial before continuing")


if __name__ == "__main__":
    main()
