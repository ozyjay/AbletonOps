import io
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from abletonops_mcp import _clip_plan_id, serve
from bridge_lock import BridgeBusy, live_bridge_lock


def request(request_id, method, **params):
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


class BridgeTests(unittest.TestCase):
    def setUp(self):
        state_directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("bridge_lock.gettempdir", return_value=state_directory))

    def exchange(self, *requests, approved_render=None, set_open_plan=None, approved_open=None, approved_clip=None,
                 approved_sample=None, approved_save=None, profile=None, project_root=None,
                 native_preview_output=None, approved_native=None, audio_wav=None, audio_sha256=None,
                 session_root=None, session_output_root=None, session_log=None):
        incoming = io.BytesIO(b"".join((json.dumps(item) + "\n").encode() for item in requests))
        outgoing = io.BytesIO()
        plan, plan_id = approved_render or (None, None)
        open_id, executable = approved_open or (None, None)
        clip_plan, clip_id = approved_clip or (None, None)
        sample_plan, sample_id = approved_sample or (None, None)
        save_plan, save_id = approved_save or (None, None)
        native_plan, native_id = approved_native or (None, None)
        options = SimpleNamespace(profile=profile, project_root=project_root, liveops="ops.exe", livecontrol="control.exe", config="library.toml",
                                  approved_render_plan=plan, approved_render_id=plan_id, set_open_plan=set_open_plan,
                                  approved_set_open_id=open_id, live_executable=executable,
                                  clip_create_plan=clip_plan, approved_clip_create_id=clip_id,
                                  approved_sample_load_plan=sample_plan, approved_sample_load_id=sample_id,
                                  approved_save_as_plan=save_plan, approved_save_as_id=save_id,
                                  browser_index_profile="local", native_preview_output=native_preview_output,
                                  approved_native_plan=native_plan, approved_native_id=native_id,
                                  audio_wav=audio_wav, audio_sha256=audio_sha256,
                                  session_root=session_root, session_output_root=session_output_root,
                                  session_log=session_log)
        serve(options, incoming, outgoing)
        return [json.loads(line) for line in outgoing.getvalue().splitlines()]

    def profile(self, name, *calls, **kwargs):
        return self.exchange(request(1, "initialize", protocolVersion="2025-06-18"),
                             {"jsonrpc": "2.0", "method": "notifications/initialized"},
                             request(2, "tools/list"),
                             *(request(i, "tools/call", name=tool, arguments=args)
                               for i, (tool, args) in enumerate(calls, 3)), profile=name, **kwargs)[1:]

    def test_offline_scope_and_exact_arguments(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        with patch("abletonops_mcp.subprocess.run", return_value=subprocess.CompletedProcess([], 0, b"{}")) as run:
            listing, *responses = self.profile("offline",
                ("liveops_list_sets", {"include_backups": False}),
                ("liveops_list_sets", {"include_backups": True}),
                ("liveops_find_samples", {"query": "--kick", "limit": 5}),
                ("livecontrol_inspect", {}), ("livecontrol_doctor", {}),
                ("liveops_list_sets", {"root": "..", "include_backups": False}),
                ("liveops_list_sets", {"include_backups": "false"}),
                ("liveops_find_samples", {"query": "kick", "limit": True}),
                ("liveops_find_samples", {"query": "kick", "limit": 101}), project_root=root)
            self.assertTrue(all(t["name"].startswith("liveops_") for t in listing["result"]["tools"]))
            self.assertEqual(run.call_count, 3)
            commands = [c.args[0] for c in run.call_args_list]
            self.assertTrue(all(cmd[0] == "ops.exe" for cmd in commands))
            self.assertNotIn("--include-backups", commands[0])
            self.assertIn("--include-backups", commands[1])
            self.assertEqual(commands[2][-7:], ["--type", "sample", "--limit", "5", "--json", "--", "--kick"])
            self.assertTrue(all(r["error"]["code"] == -32602 for r in responses[3:]))

    def test_audio_profile_only_analyzes_the_operator_selected_wav(self):
        tool = "liveops_analyze_audio"
        digest = "a" * 64
        wav = Path("Operator Bass.wav")
        with patch("abletonops_mcp.subprocess.run", return_value=subprocess.CompletedProcess(
            [], 0, b'{"status":"analyzed","analysis":"Test answer"}'
        )) as run:
            listing, result, wrong_file, too_long = self.profile(
                "audio", (tool, {"prompt": "--model=other"}), (tool, {"prompt": "Listen", "wav": "other.wav"}),
                (tool, {"prompt": "x" * 4001}), audio_wav=wav, audio_sha256=digest,
            )
            self.assertEqual([item["name"] for item in listing["result"]["tools"]], [tool])
            self.assertFalse(result["result"]["isError"])
            self.assertEqual(wrong_file["error"]["code"], -32602)
            self.assertEqual(too_long["error"]["code"], -32602)
            run.assert_called_once_with(
                ["ops.exe", "audio", "analyze", "--wav", wav, "--expected-sha256", digest,
                 "--prompt=--model=other", "--json"], capture_output=True, timeout=135, check=False,
            )
            _, denied = self.profile("offline", (tool, {"prompt": "Listen"}))
            self.assertEqual(denied["error"]["code"], -32602)

    def test_session_listening_cannot_override_operator_paths(self):
        tool = "liveops_listen_session"
        with patch("abletonops_mcp.subprocess.run", return_value=subprocess.CompletedProcess(
            [], 0, b'{"status":"analyzed","analysis":"Lead suggestion"}'
        )) as run:
            listing, valid, override = self.profile(
                "session-audio", (tool, {"track": "Bass", "scene": 1, "prompt": "Suggest a lead."}),
                (tool, {"track": "Bass", "scene": 1, "prompt": "Listen", "root": "C:/Other"}),
                session_root="projects", session_output_root="runs", session_log="Log.txt",
            )
        self.assertEqual([entry["name"] for entry in listing["result"]["tools"]], [tool])
        self.assertFalse(valid["result"]["isError"])
        self.assertEqual(override["error"]["code"], -32602)
        run.assert_called_once_with(
            ["ops.exe", "audio", "listen-session", "--track=Bass", "--scene", "1", "--prompt=Suggest a lead.",
             "--root", "projects", "--output-root", "runs", "--log", "Log.txt", "--json"],
            capture_output=True, timeout=None, check=False,
        )

    def test_browser_profiles_bind_preview_and_one_attempt_to_a_set(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        open_plan = root / "open.json"
        output = root / "native.json"
        item = {"id": "catalogue", "name": "Analog", "path": ["Analog"], "kind": "instrument", "format": None,
                "freshness": "fresh", "source_key": "private-evidence"}
        opened = {"status": "open_observed", "set": "Fixture.als", "observation_id": "current"}
        plan = {"version": 1, "status": "preview", "set_open_plan": str(open_plan), "set_observation": "current",
                "adapter": "livecontrol_native_insert", "id": "approved", "selection_effect": "Selects Analog.",
                "destination": {"track": "Fixture MIDI"}, "preview": {"item": item, "track_index": 1,
                                  "before": {"chains": [{"devices": []}]}}}
        actions = []

        def run(command, **kwargs):
            del kwargs
            route = command[2] if command[0] == "ops.exe" else "inspect"
            actions.append(route)
            if route == "apply-native-insert":
                raise subprocess.TimeoutExpired(command, 20)
            payloads = {"verify-open": opened, "inspect": {"tracks": []},
                        "browser-search": {"matches": [item], "next_offset": None},
                        "browser-resolve": {"observation_id": "current", "item": item},
                        "plan-native-insert": plan,
                        "verify-native-insert": {"status": "verified", "device": {"name": "Analog", "class_name": "UltraAnalog", "id": 1}}}
            return subprocess.CompletedProcess(command, 0, json.dumps(payloads[route]).encode())

        lookup = {"observation_id": "current", "item_id": "catalogue"}
        with patch("abletonops_mcp.subprocess.run", side_effect=run):
            listing, *responses = self.profile("browser", ("liveops_search_browser", {"query": "Analog", "limit": 2}),
                ("liveops_resolve_browser", lookup | {"observation_id": "stale"}),
                ("liveops_resolve_browser", lookup),
                ("liveops_plan_native_insert", lookup | {"track": "Fixture MIDI"}),
                ("liveops_apply_native_insert", {"plan_id": "approved"}),
                set_open_plan=open_plan, native_preview_output=output)
            self.assertEqual(len(listing["result"]["tools"]), 4)
            search, stale, resolved, preview, unavailable = responses
            self.assertNotIn("source_key", search["result"]["structuredContent"]["matches"][0])
            self.assertEqual(stale["result"]["structuredContent"]["error"]["code"], "set_changed")
            self.assertEqual(resolved["result"]["structuredContent"]["status"], "resolved")
            self.assertEqual(preview["result"]["structuredContent"]["plan_id"], "approved")
            self.assertEqual(json.loads(output.read_text()), plan)
            self.assertEqual(unavailable["error"]["code"], -32602)
            listing, wrong, unknown, replay, verified = self.profile("browser-approved",
                ("liveops_apply_native_insert", {"plan_id": "other"}),
                ("liveops_apply_native_insert", {"plan_id": "approved"}),
                ("liveops_apply_native_insert", {"plan_id": "approved"}),
                ("liveops_verify_native_insert", {"plan_id": "approved"}),
                set_open_plan=open_plan, approved_native=(output, "approved"))
            self.assertEqual(len(listing["result"]["tools"]), 2)
            self.assertEqual(wrong["error"]["code"], -32602)
            self.assertEqual(unknown["result"]["structuredContent"]["status"], "dispatch_unknown")
            self.assertEqual(replay["error"]["code"], -32602)
            self.assertEqual(verified["result"]["structuredContent"]["device"]["name"], "Analog")
        self.assertEqual(actions.count("browser-resolve"), 1)
        self.assertEqual(actions.count("apply-native-insert"), 1)

    def test_live_read_validates_and_scopes_clip_requests(self):
        slot = {"observation_id": "current", "track": "Sub Bass", "scene": 7}
        opened = {"status": "open_observed", "set": "Fixture.als", "observation_id": "current"}
        def run(command, **kwargs):
            return subprocess.CompletedProcess([], 0, json.dumps(opened if command[0] == "ops.exe" else {}).encode())
        with patch("abletonops_mcp.subprocess.run", side_effect=run) as cli:
            listing, *results = self.profile("live-read", ("livecontrol_doctor", {}),
                ("livecontrol_read_clip", slot), ("livecontrol_select_pitch", slot | {"pitch": 36}),
                ("livecontrol_inspect", {"observation_id": "invented"}),
                ("livecontrol_read_clip", slot | {"scene": 0}),
                ("livecontrol_select_pitch", slot | {"pitch": 128}),
                ("livecontrol_read_clip", slot | {"track": " "}),
                ("livecontrol_preview_clip_create", {}), ("livecontrol_apply_clip_create", {}),
                ("livecontrol_read_clip", slot | {"observation_id": "stale"}), set_open_plan="open.json")
            self.assertTrue(all("apply" not in t["name"] for t in listing["result"]["tools"]))
            commands = [c.args[0] for c in cli.call_args_list if c.args[0][0] == "control.exe"]
            self.assertEqual(len(commands), 3)
            self.assertIn("--track=Sub Bass", commands[1])
            self.assertEqual(commands[2][-2:], ["--pitch", "36"])
            self.assertTrue(all(r["error"]["code"] == -32602 for r in results[3:-1]))
            self.assertEqual(results[-1]["result"]["structuredContent"]["error"]["code"], "set_changed")

    def test_variation_reads_are_scoped_and_opt_in(self):
        target = {"observation_id": "current", "track": "Kit"}
        reads = [("livecontrol_device_tree", target),
                 ("livecontrol_read_extended_clip", target | {"scene": 1}),
                 ("livecontrol_diff_clips", target | {"from_scene": 1, "to_scene": 2})]
        opened = {"status": "open_observed", "set": "Fixture.als", "observation_id": "current"}
        with patch("abletonops_mcp.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, json.dumps(opened).encode())) as cli:
            for profile in ("offline", "live-read", "preview"):
                listing, *rejected = self.profile(profile, *reads, set_open_plan="open.json")
                self.assertFalse({n for n, _ in reads} & {t["name"] for t in listing["result"]["tools"]})
                self.assertTrue(all(r["error"]["code"] == -32602 for r in rejected))
            cli.assert_not_called()
            listing, *results = self.profile("variation", *reads, ("livecontrol_apply_clip_create", {}),
                                             ("livecontrol_preview_clip_create", {}),
                                             ("livecontrol_device_tree", target | {"observation_id": "old"}),
                                             set_open_plan="open.json")
            self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in listing["result"]["tools"]))
            self.assertTrue(all(not r["result"]["isError"] for r in results[:3]))
            self.assertTrue(all(r["error"]["code"] == -32602 for r in results[3:5]))
            self.assertTrue(results[-1]["result"]["isError"])
            commands = [c.args[0] for c in cli.call_args_list if c.args[0][0] == "control.exe"]
            self.assertEqual(commands, [
                ["control.exe", "device", "tree", "--track=Kit", "--json"],
                ["control.exe", "clip", "read", "--track=Kit", "--scene", "1", "--json", "--extended"],
                ["control.exe", "clip", "diff", "--track=Kit", "--from-scene", "1", "--to-scene", "2", "--json"],
            ])

    def test_preview_rejects_malformed_notes_before_live_contact(self):
        note = {"pitch": 60, "start": 0, "duration": 1, "velocity": 80, "mute": False}
        for clip in ({}, {"length_beats": -1, "notes": []}, {"length_beats": 4, "notes": [60]},
                     {"length_beats": 4, "notes": [note | {"pitch": True}]},
                     {"length_beats": 4, "notes": [note | {"pitch": 128}]},
                     {"length_beats": 4, "notes": [note | {"start": float("nan")}]}):
            with self.subTest(clip=clip), patch("abletonops_mcp.subprocess.run") as run:
                args = {"clip": clip, "track": "Bass", "scene": 2, "observation_id": "current"}
                _, blocked = self.profile("preview", ("livecontrol_preview_clip_create", args),
                                          set_open_plan="open.json")
                self.assertEqual(blocked["error"]["code"], -32602)
                run.assert_not_called()

    def test_preview_rejects_apply_even_with_approval_configured(self):
        with patch("abletonops_mcp.subprocess.run") as run:
            listing, blocked = self.profile("preview", ("livecontrol_apply_clip_create", {"plan_id": "id"}),
                                            set_open_plan="open.json", approved_clip=("clip.json", "id"))
            self.assertIn("livecontrol_preview_clip_create", [t["name"] for t in listing["result"]["tools"]])
            self.assertEqual(blocked["error"]["code"], -32602)
            run.assert_not_called()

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

    def test_bound_inspect_rejects_stale_observation_and_switch_during_read(self):
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        current = {"status": "open_observed", "set": "Example.als", "observation_id": "first"}
        reopened = current | {"observation_id": "second"}

        def response(data):
            return subprocess.CompletedProcess([], 0, json.dumps(data).encode())

        with patch("abletonops_mcp.subprocess.run", side_effect=[
            response(current), response({"tracks": []}), response(current),
            response(reopened),
            response(reopened), response({"tracks": []}), response(current),
        ]) as run:
            outputs = self.exchange(init, ready,
                                    request(2, "tools/call", name="livecontrol_inspect"),
                                    request(3, "tools/call", name="livecontrol_inspect",
                                            arguments={"observation_id": "first"}),
                                    request(4, "tools/call", name="livecontrol_inspect",
                                            arguments={"observation_id": "second"}),
                                    set_open_plan="open-plan.json", approved_open=("a" * 64, None))
        self.assertEqual(outputs[1]["result"]["structuredContent"],
                         {"tracks": [], "set_path": "Example.als", "observation_id": "first"})
        for output in outputs[2:]:
            self.assertEqual(output["result"]["structuredContent"]["error"]["code"], "set_changed")
        self.assertEqual([call.args[0][0] for call in run.call_args_list],
                         ["ops.exe", "control.exe", "ops.exe", "ops.exe", "ops.exe", "control.exe", "ops.exe"])
        for call in run.call_args_list:
            if call.args[0][0] == "ops.exe":
                self.assertEqual(call.args[0][-2:], ["--expected-plan-id", "a" * 64])

    def test_approved_open_holds_bridge_lock_until_liveops_returns(self):
        plan, plan_id = "approved-open.json", "a" * 64
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        apply = request(4, "tools/call", name="liveops_set_open", arguments={"plan_id": plan_id})
        self.assertEqual(self.exchange(init, ready, apply, set_open_plan=plan)[-1]["error"]["code"], -32602)
        inside = False

        @contextmanager
        def lock():
            nonlocal inside
            inside = True
            try:
                yield
            finally:
                inside = False

        def run(command, **options):
            self.assertTrue(inside)
            self.assertEqual(command, ["ops.exe", "set", "apply-open", "--plan", plan,
                                       "--expected-plan-id", plan_id, "--json", "--live-executable", "Live.exe"])
            self.assertIsNone(options["timeout"])
            return subprocess.CompletedProcess(command, 0, b'{"status":"open_observed"}')

        with patch("abletonops_mcp.live_bridge_lock", lock), patch("abletonops_mcp.subprocess.run", side_effect=run) as cli:
            responses = self.exchange(init, ready, request(2, "tools/list"),
                                      request(3, "tools/call", name="liveops_set_open",
                                              arguments={"plan_id": "different"}), apply,
                                      set_open_plan=plan, approved_open=(plan_id, "Live.exe"))
        self.assertFalse(inside)
        cli.assert_called_once()
        self.assertEqual(responses[1]["result"]["tools"][-1]["name"], "liveops_set_open")
        self.assertEqual(responses[2]["error"]["code"], -32602)
        self.assertEqual(responses[3]["result"]["structuredContent"]["status"], "open_observed")

    def test_clip_status_requires_a_current_set_scoped_selector(self):
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        selector = {"observation_id": "current", "track_index": 3, "scene": 1}
        status = request(4, "tools/call", name="livecontrol_clip_status", arguments=selector)
        self.assertEqual(self.exchange(init, ready, status)[-1]["error"]["code"], -32602)

        def response(data):
            return subprocess.CompletedProcess([], 0, json.dumps(data).encode())

        opened = response({"status": "open_observed", "set": "Fixture.als", "observation_id": "current"})
        with patch("abletonops_mcp.subprocess.run", side_effect=[
            opened, opened, response({"clip": {"name": "Audio"}}), opened,
        ]) as run:
            results = self.exchange(
                init, ready, request(2, "tools/list"),
                status | {"params": status["params"] | {"arguments": selector | {"observation_id": "previous"}}},
                status | {"id": 5, "params": status["params"] | {"arguments": selector | {"track_index": True}}},
                status, set_open_plan="open-plan.json",
            )
        self.assertIn("livecontrol_clip_status", {tool["name"] for tool in results[1]["result"]["tools"]})
        self.assertEqual(results[2]["result"]["structuredContent"]["error"]["code"], "set_changed")
        self.assertEqual(results[3]["error"]["code"], -32602)
        self.assertEqual(results[4]["result"]["structuredContent"],
                         {"clip": {"name": "Audio"}, "set_path": "Fixture.als", "observation_id": "current"})
        self.assertEqual([call.args[0] for call in run.call_args_list if call.args[0][0] == "control.exe"], [
            ["control.exe", "clip", "status", "--track-index", "3", "--scene", "1", "--json"],
        ])

    def test_sample_plan_uses_fresh_inspection_within_the_set_scope(self):
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        params = {"observation_id": "current", "root": "Samples", "relative_path": "--kick.wav",
                  "track": "Audio", "scene": 2}
        plan = request(3, "tools/call", name="liveops_plan_sample_load", arguments=params)
        self.assertEqual(self.exchange(init, ready, plan)[-1]["error"]["code"], -32602)
        before = {"tracks": [{"name": "Audio"}]}
        verified = {"status": "open_observed", "set": "Fixture.als", "observation_id": "current"}
        returned = iter([verified, verified, before, {"status": "preview"}, verified,
                         verified, before, {"status": "preview"}, verified | {"observation_id": "new"}])

        def run(command, **_options):
            if command[1:3] == ["library", "plan-load"]:
                inspection = command[command.index("--inspection") + 1]
                self.assertEqual(json.loads(inspection.read_text()), before)
                self.assertIn("--set-title=Fixture", command)
                self.assertEqual(command[-2:], ["--", "--kick.wav"])
            return subprocess.CompletedProcess([], 0, json.dumps(next(returned)).encode())

        stale = request(2, "tools/call", name="liveops_plan_sample_load",
                        arguments=params | {"observation_id": "previous"})
        with (patch("abletonops_mcp.subprocess.run", side_effect=run) as cli,
              patch("abletonops_mcp.token_hex", return_value="preview-id")):
            results = self.exchange(init, ready, stale, plan, plan | {"id": 4}, set_open_plan="open-plan.json")
        self.assertEqual(results[1]["result"]["structuredContent"]["error"]["code"], "set_changed")
        self.assertEqual(results[2]["result"]["structuredContent"],
                         {"status": "preview", "before": before, "set_path": "Fixture.als",
                          "observation_id": "current", "plan_id": "preview-id"})
        self.assertEqual(results[3]["result"]["structuredContent"]["error"]["code"], "set_changed")
        self.assertEqual(cli.call_count, 9)

    def test_sample_verification_uses_server_preview_and_reads_without_dispatch(self):
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        verified = {"status": "open_observed", "set": "Fixture.als", "observation_id": "current"}
        before, after = {"tracks": [{"name": "Audio"}]}, {"tracks": [{"name": "Kick"}]}
        preview = {"status": "preview", "destination": {"set_title": "Fixture", "scene": 2},
                   "target_observation": {"track_index": 3}}
        clip = {"properties": {"file_path": "Kick.wav"}}
        outputs = iter([
            verified, before, preview, verified,
            verified, before, {"error": {"code": "load_unverified"}}, verified,
            verified, after, clip, {"status": "verified"}, verified,
            verified | {"observation_id": "next"},
        ])

        def run(command, **_options):
            data = next(outputs)
            if command[1:3] == ["clip", "audio"]:
                self.assertEqual(command, ["control.exe", "clip", "audio", "--track-index", "3", "--scene", "2", "--json"])
            if command[1:3] == ["library", "verify-load"]:
                records = {key: json.loads(command[command.index(key) + 1].read_text())
                           for key in ("--plan", "--before", "--after")}
                self.assertEqual(records["--plan"]["plan_id"], "approved-preview")
                self.assertEqual(records["--before"], before)
                if "--clip" in command:
                    self.assertEqual(records["--after"], after)
                    self.assertEqual(json.loads(command[command.index("--clip") + 1].read_text()), clip)
                else:
                    self.assertEqual(records["--after"], before)
            return subprocess.CompletedProcess([], int("error" in data), json.dumps(data).encode())

        plan = request(2, "tools/call", name="liveops_plan_sample_load",
                       arguments={"observation_id": "current", "root": "Samples", "relative_path": "Kick.wav",
                                  "track": "Audio", "scene": 2})
        verify = request(4, "tools/call", name="liveops_verify_sample_load", arguments={"plan_id": "approved-preview"})
        with (patch("abletonops_mcp.subprocess.run", side_effect=run) as cli,
              patch("abletonops_mcp.token_hex", return_value="approved-preview")):
            results = self.exchange(
                init, ready, plan,
                request(3, "tools/call", name="liveops_verify_sample_load", arguments={"plan_id": "other-preview"}),
                verify, verify | {"id": 5}, verify | {"id": 6}, set_open_plan="open-plan.json")
        self.assertEqual(results[2]["error"]["code"], -32602)
        self.assertEqual(results[3]["result"]["structuredContent"]["error"]["code"], "load_unverified")
        self.assertEqual(results[4]["result"]["structuredContent"]["status"], "verified")
        self.assertEqual(results[5]["result"]["structuredContent"]["error"]["code"], "set_changed")
        self.assertEqual(cli.call_count, 14)

    def test_clip_preview_apply_checks_exact_payload_and_keeps_unknown_dispatch(self):
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        opened = {"status": "open_observed", "set": "Fixture.als", "observation_id": "current"}
        before = {"tracks": [{"name": "MIDI"}], "scenes": [{"scene": 1}]}
        clip = {"length_beats": 4, "notes": []}
        selection = {"observation_id": "current", "track": "MIDI", "scene": 1, "clip": clip}
        preview_request = request(2, "tools/call", name="livecontrol_preview_clip_create", arguments=selection)
        dry = {"status": "dry_run", "track": "MIDI", "scene": 1, "length_beats": 4, "note_count": 0}

        def check_notes(command, dry_run):
            self.assertEqual(command[0:4], ["control.exe", "clip", "create", "--track=MIDI"])
            self.assertEqual("--dry-run" in command, dry_run)
            self.assertEqual(json.loads(command[command.index("--notes") + 1].read_text()), clip)

        results = iter([opened, before, dry, opened])

        def preview_cli(command, **_options):
            if command[1:3] == ["clip", "create"]:
                check_notes(command, True)
            return subprocess.CompletedProcess([], 0, json.dumps(next(results)).encode())

        with patch("abletonops_mcp.subprocess.run", side_effect=preview_cli):
            preview = self.exchange(init, ready, preview_request, set_open_plan="open-plan.json")[-1]
        preview = preview["result"]["structuredContent"]
        expected = dry | {"set_path": "Fixture.als", "observation_id": "current", "clip": clip, "before": before}
        self.assertEqual(preview, expected | {"plan_id": _clip_plan_id(expected)})
        apply = request(5, "tools/call", name="livecontrol_apply_clip_create", arguments={"plan_id": preview["plan_id"]})
        self.assertEqual(self.exchange(init, ready, apply, set_open_plan="open-plan.json")[-1]["error"]["code"], -32602)

        path = Path(self.enterContext(TemporaryDirectory())) / "clip.json"
        path.write_text(json.dumps(preview | {"scene": 2}))
        approval = (path, preview["plan_id"])
        with patch("abletonops_mcp.subprocess.run") as cli:
            rejected = self.exchange(init, ready, apply, set_open_plan="open-plan.json", approved_clip=approval)[-1]
        cli.assert_not_called()
        self.assertEqual(rejected["error"]["code"], -32602)
        path.write_text(json.dumps(preview))

        checks = iter([opened, before])
        with (patch("abletonops_mcp.TemporaryDirectory", side_effect=PermissionError("notes directory")),
              patch("abletonops_mcp.subprocess.run", side_effect=lambda *_a, **_k:
                    subprocess.CompletedProcess([], 0, json.dumps(next(checks)).encode())) as cli):
            failed = self.exchange(init, ready, apply, set_open_plan="open-plan.json", approved_clip=approval)[-1]
        self.assertEqual(failed["result"]["structuredContent"]["error"]["code"], "cli_unavailable")
        self.assertEqual(cli.call_count, 2)

        results = iter([opened, {"tracks": []}, opened, before, opened, {"status": "verified"},
                        opened | {"observation_id": "next"}])

        def apply_cli(command, **options):
            if command[1:3] == ["clip", "create"]:
                check_notes(command, False)
                self.assertIsNone(options["timeout"])
            return subprocess.CompletedProcess([], 0, json.dumps(next(results)).encode())

        with patch("abletonops_mcp.subprocess.run", side_effect=apply_cli) as cli:
            outputs = self.exchange(init, ready, apply | {"id": 4}, apply, apply | {"id": 6},
                                    set_open_plan="open-plan.json", approved_clip=approval)
        self.assertEqual(outputs[1]["result"]["structuredContent"]["error"]["code"], "set_changed")
        self.assertEqual(outputs[2]["result"]["structuredContent"]["status"], "dispatch_unknown")
        self.assertEqual(outputs[3]["error"]["code"], -32602)
        self.assertEqual(sum(call.args[0][1:3] == ["clip", "create"] for call in cli.call_args_list), 1)

        results = iter([opened, before, opened])
        with patch("abletonops_mcp.subprocess.run", side_effect=apply_cli) as cli:
            retried = self.exchange(init, ready, apply, set_open_plan="open-plan.json", approved_clip=approval)
            self.assertIn("already attempted", retried[-1]["error"]["message"])
            self.assertFalse(any(c.args[0][1:3] == ["clip", "create"] for c in cli.call_args_list))

    def test_save_as_handoff_retires_the_old_scope_and_verifies_saved_files(self):
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        source = "Fixture.als"
        opened = {"status": "open_observed", "set": source, "observation_id": "current"}
        before = {"tracks": [{"name": "Bass edit"}]}
        plan = {"status": "save_as_plan", "id": "reviewed-plan", "source": source, "destination": "Fixture v2.als"}
        checked = {"status": "save_as_output_verified"}
        outputs = iter([opened, before, plan, opened, {"status": "rejected"}, checked])

        def run(command, **_options):
            if command[1:3] == ["set", "plan-save-as"]:
                self.assertIn("--track-name=Bass edit", command)
                self.assertEqual(command[command.index("--destination") + 1], Path("Fixture v2.als"))
            if command[1:3] == ["set", "verify-save-as"]:
                self.assertEqual(json.loads(command[command.index("--plan") + 1].read_text()), plan)
            result = next(outputs)
            return subprocess.CompletedProcess([], int(result["status"] == "rejected") if "status" in result else 0,
                                               json.dumps(result).encode())

        target = {"observation_id": "current", "destination_name": "Fixture v2.als", "track_name": "Bass edit"}
        prepare = request(3, "tools/call", name="liveops_prepare_save_as", arguments=target)
        verify = request(6, "tools/call", name="liveops_verify_save_as", arguments={"plan_id": plan["id"]})
        with patch("abletonops_mcp.subprocess.run", side_effect=run) as cli:
            responses = self.exchange(
                init, ready,
                request(2, "tools/call", name="liveops_prepare_save_as",
                        arguments=target | {"destination_name": "../Elsewhere.als"}),
                prepare, request(4, "tools/call", name="livecontrol_inspect"),
                request(5, "tools/call", name="liveops_verify_save_as", arguments={"plan_id": "other"}),
                verify, verify | {"id": 7}, set_open_plan="open-plan.json")
        self.assertEqual(responses[1]["error"]["code"], -32602)
        self.assertEqual(responses[2]["result"]["structuredContent"]["plan"], plan)
        self.assertEqual(responses[3]["result"]["structuredContent"]["error"]["code"], "set_scope_retired")
        self.assertEqual(responses[4]["error"]["code"], -32602)
        self.assertTrue(responses[5]["result"]["isError"])
        self.assertEqual(responses[6]["result"]["structuredContent"], checked)
        self.assertEqual([call.args[0][0] for call in cli.call_args_list],
                         ["ops.exe", "control.exe", "ops.exe", "ops.exe", "ops.exe", "ops.exe"])

        fresh = opened | {"observation_id": "reopened"}
        with patch("abletonops_mcp.subprocess.run", side_effect=[
            subprocess.CompletedProcess([], 0, json.dumps(item).encode()) for item in (opened, fresh, before, fresh)
        ]) as cli:
            responses = self.exchange(init, ready, request(2, "tools/call", name="livecontrol_inspect"),
                                      request(3, "tools/call", name="livecontrol_inspect"),
                                      set_open_plan="open-plan.json")
        self.assertEqual(responses[1]["result"]["structuredContent"]["error"]["code"], "set_scope_retired")
        self.assertEqual(responses[2]["result"]["structuredContent"]["observation_id"], "reopened")
        self.assertEqual([call.args[0][0] for call in cli.call_args_list],
                         ["ops.exe", "ops.exe", "control.exe", "ops.exe"])

    def test_approved_automated_sample_apply_and_verify_use_the_liveops_plan(self):
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        plan_id = "a" * 64
        path = Path(self.enterContext(TemporaryDirectory())) / "sample.json"
        plan = {"id": plan_id, "adapter": "abletonosc_sample_bridge", "set_path": "Fixture.als",
                "observation_id": "reviewed"}
        path.write_text(json.dumps(plan), encoding="utf-8")
        apply = request(4, "tools/call", name="liveops_apply_sample_load", arguments={"plan_id": plan_id})
        verify = request(5, "tools/call", name="liveops_verify_automated_sample_load", arguments={"plan_id": plan_id})
        self.assertEqual(self.exchange(init, ready, apply, set_open_plan="open.json")[-1]["error"]["code"], -32602)
        opened = {"status": "open_observed", "set": "Fixture.als", "observation_id": "reviewed"}
        changed = opened | {"observation_id": "changed"}
        samples = iter((opened, {"status": "verified"}, opened,
                        opened, {"status": "verified"}, opened,
                        opened, {"status": "verified"}, changed))
        lock_held = False

        @contextmanager
        def lock():
            nonlocal lock_held
            lock_held = True
            try:
                yield
            finally:
                lock_held = False

        def run(command, **kwargs):
            self.assertTrue(lock_held)
            if command[1] == "library":
                self.assertIsNone(kwargs["timeout"])
                self.assertEqual(command[3:], ["--plan", path, "--expected-plan-id", plan_id, "--json"])
            return subprocess.CompletedProcess(command, 0, json.dumps(next(samples)).encode())

        with (patch("abletonops_mcp.live_bridge_lock", lock),
              patch("abletonops_mcp.subprocess.run", side_effect=run) as cli):
            results = self.exchange(init, ready, request(2, "tools/list"),
                                    apply | {"params": apply["params"] | {"arguments": {"plan_id": "bad"}}},
                                    apply, verify, apply | {"id": 6}, set_open_plan="open.json",
                                    approved_sample=(path, plan_id))
        self.assertEqual(results[2]["error"]["code"], -32602)
        self.assertEqual(results[3]["result"]["structuredContent"]["status"], "verified")
        self.assertEqual(results[4]["result"]["structuredContent"]["status"], "verified")
        self.assertEqual(results[5]["result"]["structuredContent"]["status"], "dispatch_unknown")
        self.assertEqual([call.args[0][2] for call in cli.call_args_list if call.args[0][1] == "library"],
                         ["apply-sample-load", "verify-sample-load", "apply-sample-load"])

    def test_automated_save_as_retires_scope_before_dispatch_and_allows_verification(self):
        init = request(1, "initialize", protocolVersion="2025-06-18")
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        path = Path(self.enterContext(TemporaryDirectory())) / "save.json"
        plan = {"schema": 3, "status": "save_as_plan_v3", "source": "Fixture.als",
                "prepared_dialog": {"observation_id": "reviewed"}}
        plan_id = _clip_plan_id(plan)
        path.write_text(json.dumps(plan | {"id": plan_id}), encoding="utf-8")
        opened = {"status": "open_observed", "set": "Fixture.als", "observation_id": "reviewed"}
        apply = request(3, "tools/call", name="liveops_apply_save_as", arguments={"plan_id": plan_id})
        verify = request(5, "tools/call", name="liveops_verify_automated_save_as", arguments={"plan_id": plan_id})
        self.assertEqual(self.exchange(init, ready, apply, set_open_plan="open.json")[-1]["error"]["code"], -32602)
        from bridge_lock import set_observation_retired

        checks = iter((opened, None, opened, {"status": "save_as_output_verified"}))

        def run(command, **kwargs):
            result = next(checks)
            if command[2] == "apply-save-as":
                self.assertTrue(set_observation_retired("reviewed"))
                self.assertIsNone(kwargs["timeout"])
                self.assertEqual(command[3:], ["--plan", path, "--expected-plan-id", plan_id, "--json"])
                return subprocess.CompletedProcess(command, 1, b"no JSON")
            if command[2] == "verify-save-as":
                self.assertEqual(command[3:], ["--plan", path, "--expected-plan-id", plan_id, "--json"])
            return subprocess.CompletedProcess(command, 0, json.dumps(result).encode())

        with patch("abletonops_mcp.subprocess.run", side_effect=run) as cli:
            responses = self.exchange(init, ready, request(2, "tools/list"), apply,
                                      request(4, "tools/call", name="livecontrol_inspect"), verify,
                                      set_open_plan="open.json", approved_save=(path, plan_id))
        self.assertEqual(responses[2]["result"]["structuredContent"]["status"], "dispatch_unknown")
        self.assertEqual(responses[3]["result"]["structuredContent"]["error"]["code"], "set_scope_retired")
        self.assertEqual(responses[4]["result"]["structuredContent"]["status"], "save_as_output_verified")
        self.assertEqual(cli.call_count, 4)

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
