import io
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from abletonops_mcp import serve
from bridge_lock import BridgeBusy, live_bridge_lock


def request(request_id, method, **params):
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


class BridgeTests(unittest.TestCase):
    def exchange(self, *requests, approved_render=None):
        incoming = io.BytesIO(b"".join((json.dumps(item) + "\n").encode() for item in requests))
        outgoing = io.BytesIO()
        plan, plan_id = approved_render or (None, None)
        options = SimpleNamespace(liveops="ops.exe", livecontrol="control.exe", config="library.toml",
                                  approved_render_plan=plan, approved_render_id=plan_id)
        serve(options, incoming, outgoing)
        return [json.loads(line) for line in outgoing.getvalue().splitlines()]

    def test_discovery_and_calls_delegate_to_fixed_commands(self):
        with patch("abletonops_mcp.subprocess.run", side_effect=[
            subprocess.CompletedProcess([], 0, b'{"matches": []}'),
            subprocess.CompletedProcess([], 1, b'{"error": {"code": "timeout"}}'),
            subprocess.CompletedProcess([], 0, b'{"operations": [{"command": "list-sets"}]}'),
            subprocess.CompletedProcess([], 0, b'{"operations": [{"command": "inspect"}]}'),
        ]) as run:
            responses = self.exchange(
                request(0, "tools/list"), request(1, "initialize", protocolVersion="2025-06-18"),
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                request(2, "tools/list"),
                request(3, "tools/call", name="liveops_search_library", arguments={"query": "--help"}),
                request(4, "tools/call", name="livecontrol_inspect"),
                request(5, "tools/call", name="livecontrol_inspect", arguments={"write": True}),
                request(6, "tools/call", name="liveops_capabilities"),
                request(7, "tools/call", name="livecontrol_capabilities"),
            )
        self.assertEqual([item["id"] for item in responses], list(range(8)))
        self.assertEqual(responses[0]["error"]["code"], -32002)
        self.assertEqual(responses[1]["result"]["capabilities"], {"tools": {}})
        self.assertEqual({tool["name"] for tool in responses[2]["result"]["tools"]}, {
            "liveops_capabilities", "livecontrol_capabilities", "liveops_search_library", "livecontrol_inspect",
        })
        self.assertEqual(responses[3]["result"]["structuredContent"], {"matches": []})
        self.assertTrue(responses[4]["result"]["isError"])
        self.assertEqual(responses[5]["error"]["code"], -32602)
        self.assertEqual(responses[6]["result"]["structuredContent"]["operations"][0]["command"], "list-sets")
        self.assertEqual(responses[7]["result"]["structuredContent"]["operations"][0]["command"], "inspect")
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            ["ops.exe", "library", "search", "--config", "library.toml", "--json", "--", "--help"],
            ["control.exe", "inspect", "--json"],
            ["ops.exe", "capabilities", "--json"],
            ["control.exe", "capabilities", "--json"],
        ])

    def test_render_requires_configured_approval_and_holds_lock_through_cli(self):
        plan = "reviewed-plan.json"
        plan_id = "a" * 64
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        apply = request(4, "tools/call", name="liveops_render_apply", arguments={"plan_id": plan_id})
        self.assertEqual(self.exchange(init, ready, apply)[-1]["error"]["code"], -32602)
        held = False

        @contextmanager
        def lock():
            nonlocal held
            held = True
            try:
                yield
            finally:
                held = False

        def run(command, **options):
            self.assertTrue(held)
            self.assertEqual(command, ["ops.exe", "render", "apply", "--plan", plan,
                                       "--expected-plan-id", plan_id, "--json"])
            self.assertIsNone(options["timeout"])
            return subprocess.CompletedProcess(command, 0, b'{"status":"verified_output"}')

        with patch("abletonops_mcp.live_bridge_lock", lock), patch("abletonops_mcp.subprocess.run", side_effect=run) as cli:
            responses = self.exchange(init, ready, request(2, "tools/list"),
                                      request(3, "tools/call", name="liveops_render_apply",
                                              arguments={"plan_id": "stale"}), apply,
                                      approved_render=(plan, plan_id))
        self.assertFalse(held)
        cli.assert_called_once()
        self.assertEqual(responses[1]["result"]["tools"][-1]["name"], "liveops_render_apply")
        self.assertEqual(responses[2]["error"]["code"], -32602)
        self.assertEqual(responses[3]["result"]["structuredContent"]["status"], "verified_output")

        @contextmanager
        def busy():
            raise BridgeBusy("Another client is active.")
            yield

        with patch("abletonops_mcp.live_bridge_lock", busy), patch("abletonops_mcp.subprocess.run") as cli:
            result = self.exchange(init, ready, apply, approved_render=(plan, plan_id))[-1]["result"]
        cli.assert_not_called()
        self.assertEqual(result["structuredContent"]["error"]["code"], "bridge_busy")

    @unittest.skipUnless(sys.platform == "win32", "Windows named mutex")
    def test_bridge_lock_is_shared_across_processes_and_released(self):
        name = fr"Local\AbletonOps.Test.{uuid4()}"
        program = """import bridge_lock
import sys
bridge_lock.MUTEX_NAME = sys.argv[1]
try:
    with bridge_lock.live_bridge_lock(timeout_ms=50):
        print('acquired')
except bridge_lock.BridgeBusy:
    print('busy')
"""

        def compete():
            result = subprocess.run([sys.executable, "-c", program, name], cwd=Path(__file__).parent,
                                    capture_output=True, text=True, timeout=10, check=True)
            return result.stdout.strip()

        with patch("bridge_lock.MUTEX_NAME", name):
            with live_bridge_lock():
                self.assertEqual(compete(), "busy")
            self.assertEqual(compete(), "acquired")
