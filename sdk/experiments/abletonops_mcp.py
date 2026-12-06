"""Local MCP stdio prototype for AbletonOps discovery, search and inspection."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import re
import subprocess
import sys

from bridge_lock import BridgeBusy, live_bridge_lock


PROTOCOL_VERSION = "2025-06-18"
TOOLS = [
    {
        "name": "liveops_capabilities",
        "description": "Read LiveOps execution routes and recorded host verification.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "livecontrol_capabilities",
        "description": "Read LiveControl operations and recorded host verification.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "liveops_search_library",
        "description": "Search the configured LiveOps library index.",
        "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}},
                        "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "livecontrol_inspect",
        "description": "Read the current Ableton Live Set track, scene, and slot inventory.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
]
RENDER_TOOL = {
    "name": "liveops_render_apply",
    "description": "Apply the render plan explicitly approved in this MCP server's launch options.",
    "inputSchema": {"type": "object", "properties": {"plan_id": {"type": "string"}},
                    "required": ["plan_id"], "additionalProperties": False},
    "annotations": {"readOnlyHint": False, "destructiveHint": False},
}


class RequestError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def call_tool(options, params):
    name = params.get("name")
    arguments = params.get("arguments", {})
    if not isinstance(arguments, dict):
        raise RequestError(-32602, "Tool arguments must be an object.")
    timeout = 20
    if name == RENDER_TOOL["name"] and options.approved_render_plan is not None:
        if arguments != {"plan_id": options.approved_render_id}:
            raise RequestError(-32602, "Supply the exact plan ID approved for this server.")
        command = [options.liveops, "render", "apply", "--plan", options.approved_render_plan,
                   "--expected-plan-id", options.approved_render_id, "--json"]
        lock = live_bridge_lock()
        # LiveOps owns the adapter deadlines and can preserve an uncertain render's staging state.
        timeout = None
    elif name in ("liveops_capabilities", "livecontrol_capabilities") and not arguments:
        executable = options.liveops if name == "liveops_capabilities" else options.livecontrol
        command = [executable, "capabilities", "--json"]
        lock = nullcontext()
    elif name == "livecontrol_inspect" and not arguments:
        command = [options.livecontrol, "inspect", "--json"]
        lock = live_bridge_lock()
    elif name == "liveops_search_library" and arguments.keys() <= {"query"}:
        query = arguments.get("query", "")
        if not isinstance(query, str) or "\x00" in query:
            raise RequestError(-32602, "Query must be a text string.")
        command = [options.liveops, "library", "search", "--config", options.config, "--json", "--", query]
        lock = nullcontext()
    else:
        raise RequestError(-32602, "Unknown tool or unsupported arguments.")

    try:
        with lock:
            process = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
        data = json.loads(process.stdout)
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object.")
        failed = process.returncode != 0
    except subprocess.TimeoutExpired:
        data, failed = {"error": {"code": "cli_timeout", "message": "The CLI exceeded 20 seconds."}}, True
    except BridgeBusy as error:
        data, failed = {"error": {"code": "bridge_busy", "message": str(error)}}, True
    except (OSError, ValueError):
        data, failed = {"error": {"code": "cli_unavailable", "message": "The CLI produced no usable JSON."}}, True
    return {"content": [{"type": "text", "text": json.dumps(data)}], "structuredContent": data, "isError": failed}


def dispatch(options, request, state):
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        raise RequestError(-32600, "Invalid JSON-RPC request.")
    method = request["method"]
    if "id" not in request:
        if method == "notifications/initialized" and state["phase"] == "initializing":
            state["phase"] = "ready"
        return None
    if type(request["id"]) not in (int, str):
        raise RequestError(-32600, "Request ID must be an integer or string.")
    params = request.get("params", {})
    if not isinstance(params, dict):
        raise RequestError(-32602, "Request parameters must be an object.")
    if method == "ping":
        return {}
    if method == "initialize" and state["phase"] == "new" and isinstance(params.get("protocolVersion"), str):
        state["phase"] = "initializing"
        return {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                "serverInfo": {"name": "abletonops-prototype", "version": "0.1.0"}}
    if state["phase"] != "ready":
        raise RequestError(-32002, "The MCP session is not initialized.")
    if method == "tools/list":
        return {"tools": TOOLS if options.approved_render_plan is None else [*TOOLS, RENDER_TOOL]}
    if method == "tools/call":
        return call_tool(options, params)
    raise RequestError(-32601, "Method not supported.")


def serve(options, incoming, outgoing):
    state = {"phase": "new"}
    for line in incoming:
        request_id = None
        try:
            request = json.loads(line)
            if isinstance(request, dict) and type(request.get("id")) in (int, str):
                request_id = request.get("id")
            result = dispatch(options, request, state)
            if result is None:
                continue
            payload = {"result": result}
        except ValueError:
            payload = {"error": {"code": -32700, "message": "Invalid JSON."}}
        except RequestError as error:
            payload = {"error": {"code": error.code, "message": str(error)}}
        response = json.dumps({"jsonrpc": "2.0", "id": request_id, **payload})
        outgoing.write((response + "\n").encode("utf-8"))
        outgoing.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("liveops", "livecontrol", "config"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--approved-render-plan", type=Path, help="Enable render apply for this reviewed file.")
    parser.add_argument("--approved-render-id", help="ID from the reviewed render plan.")
    options = parser.parse_args()
    for name in ("liveops", "livecontrol", "config"):
        path = getattr(options, name)
        if not path.is_file():
            parser.error(f"--{name} must refer to an existing file.")
        if name != "config" and path.resolve().suffix.lower() != ".exe":
            parser.error(f"--{name} must refer to an installed Windows executable.")
        setattr(options, name, path.resolve())
    if (options.approved_render_plan is None) != (options.approved_render_id is None):
        parser.error("Supply --approved-render-plan and --approved-render-id together.")
    if options.approved_render_plan is not None:
        if (not options.approved_render_plan.is_file()
                or not re.fullmatch(r"[0-9a-f]{64}", options.approved_render_id)):
            parser.error("Provide an existing render plan and its 64-character lowercase SHA-256 ID.")
        options.approved_render_plan = options.approved_render_plan.resolve()
    serve(options, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
