from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from livecontrol.cli import main
from livecontrol.osc import LiveControlError
from support import AbletonOSCDouble, CLIHarness, ROUTES, backend_error, dropped


class SetCommands(CLIHarness):
    def test_inspect_rejects_stale_scene_echo(self):
        with AbletonOSCDouble(self.listener) as server:
            server.next("/live/scene/get/name", lambda double, args: (99, "stale"))
            self.call("inspect", code="timeout")
            self.assertEqual(server.writes, [])

    def test_song_read_and_selection_allow_missing_objects_and_report_field_errors(self):
        with AbletonOSCDouble(self.listener) as server:
            self.assertEqual(self.call("song", "read"), {"tempo": 123.75, "signature_numerator": 4,
                             "signature_denominator": 4, "root_note": 0, "groove_amount": 0.0, "scale_name": "Major"})
            server.next("/live/song/get/root_note", backend_error)
            self.call("song", "read", code="abletonosc_error")
            server.selection.update(clip=(1, 2), track=(-1,))
            server.next("/live/view/get/selected_device", backend_error)
            result = self.call("song", "selection")
            self.assertEqual(result["selection"], {"track": None, "scene": {"scene": 1},
                                                   "clip": {"track_index": 2, "scene": 3}})
            self.assertIn("scripted backend error", result["unavailable"]["device"])
            server.selection["scene"] = (False,)
            self.call("song", "selection", code="unexpected_reply")
            self.assertEqual(server.writes, [])

    def test_recording_modes_verify_one_setter_and_recover_by_reading(self):
        modes = ("session_record", "record_mode", "arrangement_overdub")
        with AbletonOSCDouble(self.listener) as server:
            args = ("song", "recording")
            self.assertEqual(self.call(*args), dict.fromkeys(modes, False))
            for mode in modes:
                with self.subTest(mode=mode):
                    result = self.repeat(server, *args, "--mode", mode, "--enabled",
                                         invalid=(*args, "--mode", mode))
                    self.assertTrue(result["observed"])
                    read = f"/live/song/get/{mode}"
                    server.next(read, dropped, offset=2)
                    self.call(*args, "--mode", mode, "--no-enabled", code="write_unverified")
                    self.assertFalse(self.call(*args)[mode])
            self.assertEqual(server.writes, [(f"/live/song/set/{mode}", (enabled,))
                                             for mode in modes for enabled in (True, False)])

    def test_capture_and_restore_are_dispatch_only(self):
        with AbletonOSCDouble(self.listener) as server:
            for action, endpoint in (("capture-midi", "capture_midi"), ("restore-automation", "re_enable_automation")):
                with self.subTest(action=action):
                    before = self.call("inspect")
                    full = "/live/song/" + endpoint
                    server.next(full, dropped)
                    self.assertEqual(self.call("song", action), {"status": "sent", "action": action})
                    self.assertEqual(self.call("inspect"), before)
                    # A local send failure is distinct from a successfully dispatched command with unknown delivery.
                    out, err = StringIO(), StringIO()
                    with patch("livecontrol.backends.abletonosc.Connection") as connect, \
                            redirect_stdout(out), redirect_stderr(err):
                        send = connect.return_value.__enter__.return_value.send
                        send.side_effect = LiveControlError("osc_io", "scripted send failed")
                        self.assertEqual(main(["song", action, "--json"]), 1)
                    self.assertEqual(json.loads(out.getvalue())["error"]["code"], "osc_io")
                    self.assertEqual(err.getvalue(), "livecontrol: scripted send failed\n")
                    send.assert_called_once()
            self.assertEqual(server.writes, [("/live/song/capture_midi", ()), ("/live/song/re_enable_automation", ())])

    def test_track_reads_and_all_mixer_fields(self):
        fields = {"color": (123, -1), "volume": (0.5, 2), "panning": (-0.5, -2), "mute": (True, 2),
                  "solo": (True, 2), "arm": (True, 2), "current_monitoring_state": (2, 3), "name": ("Renamed", 42)}
        with AbletonOSCDouble(self.listener) as server:
            server.tracks[1]["can_be_armed"] = False
            sentinel = deepcopy(server.tracks[1])
            args = ("--track-index", "1")
            self.assertEqual(self.call("track", "read", *args)["properties"]["name"], "Drums")
            self.assertNotIn("arm", self.call("track", "read", "--track-index", "2")["properties"])
            self.call("track", "read", "--track-index", "0", code="track_not_found")
            self.call("track", "read", "--track-index", "3", code="track_not_found")
            self.assertEqual(server.writes, [])
            for field, (value, invalid) in fields.items():
                with self.subTest(field=field):
                    setter = ("track", "set", *args, "--property", field, "--value")
                    result = self.repeat(server, *setter, json.dumps(value), invalid=(*setter, json.dumps(invalid)))
                    self.assertEqual(result["observed"], value)
                    self.assertEqual(self.call("track", "read", *args)["properties"][field], value)
            self.assertEqual(server.tracks[1], sentinel)
            self.assertEqual(server.writes, [(f"/live/track/set/{field}", (0, value))
                                             for field, (value, _) in fields.items()])

    def test_scene_reads_and_both_setters(self):
        with AbletonOSCDouble(self.listener) as server:
            self.assertEqual(self.call("scene", "read", "--scene", "3")["name"], "Blank")
            self.call("scene", "read", "--scene", "0", code="invalid_scene")
            self.call("scene", "read", "--scene", "4", code="invalid_scene")
            self.assertEqual(server.writes, [])
            for field, value, invalid in (("color", 42, -1), ("name", "New name", 42)):
                setter = ("scene", "set", "--scene", "1", "--property", field, "--value")
                self.assertEqual(self.repeat(server, *setter, json.dumps(value), invalid=(*setter, invalid))["observed"], value)
                self.assertEqual(self.call("scene", "read", "--scene", "1")[field], value)
            self.assertEqual(server.scenes[1:], ("Variation", "Blank"))
            self.assertEqual(server.scene_values[1:], [server.scene_defaults()] * 2)
            self.assertEqual(server.writes, [("/live/scene/set/color", (0, 42)), ("/live/scene/set/name", (0, "New name"))])

    def test_track_and_scene_structure_round_trip(self):
        for group, attribute, new_name in (("track", "names", "New midi"), ("scene", "scenes", "New scene")):
            with self.subTest(group=group), AbletonOSCDouble(self.listener) as server:
                original = getattr(server, attribute)
                prior_clips = deepcopy(server.clips)
                create = (group, "create", "--kind", "midi") if group == "track" else (group, "create")
                invalid = (group, "create", "--kind", "bus") if group == "track" else (group, "create", "--scene", "4")
                self.assertEqual(self.repeat(server, *create, invalid=invalid)["observed"], [*original, new_name])
                if group == "track":
                    self.assertEqual(self.repeat(server, group, "create", "--kind", "audio",
                                                 invalid=invalid)["observed"], [*original, new_name, "New audio"])
                    # Neither a duplicate nor a delete may guess which matching track was intended.
                    names = server.names
                    server.names = (names[0], names[0], *names[2:])
                    for action in ("duplicate", "delete"):
                        self.call(group, action, "--track", names[0], code="ambiguous_track")
                    server.names = names
                before = getattr(server, attribute)
                selector = "--track-index" if group == "track" else "--scene"
                code = "track_not_found" if group == "track" else "invalid_scene"
                self.assertEqual(self.repeat(server, group, "duplicate", selector, 1, code=code,
                                             invalid=(group, "duplicate", selector, 0))["observed"],
                                 [before[0], f"{before[0]} copy", *before[1:]])
                self.assertEqual(self.repeat(server, group, "delete", selector, 2, code=code,
                                             invalid=(group, "delete", selector, 0))["observed"], list(before))
                method = "create_midi_track" if group == "track" else "create_scene"
                writes = [(f"/live/song/{method}", (-1,))]
                if group == "track":
                    writes.append(("/live/song/create_audio_track", (-1,)))
                self.assertEqual(server.writes, writes + [(f"/live/song/duplicate_{group}", (0,)),
                                                         (f"/live/song/delete_{group}", (1,))])
                self.assertEqual(server.clips, prior_clips)

    def test_send_bounds_and_each_routing_port(self):
        with AbletonOSCDouble(self.listener) as server:
            sentinel = deepcopy(server.tracks[1])
            selection = ("--track", "Drums")
            send = ("track", "send", *selection, "--send")
            routing = ("track", "routing", *selection)
            self.assertEqual(self.call(*send, 1)["value"], 0.0)
            self.call(*send, 0, code="usage")
            self.call(*send, 2, code="abletonosc_error")
            reads = self.call(*routing)["routing"]
            self.call("track", "routing", "--track-index", 0, code="track_not_found")
            self.assertEqual(server.writes, [])
            self.repeat(server, *send, 1, "--value", 0.5, invalid=(*send, 1, "--value", 1.5))
            self.assertEqual(self.call(*send, 1)["value"], 0.5)
            expected = [("/live/track/set/send", (0, 0, 0.5))]
            for port, field in zip(("input-type", "input-channel", "output-type", "output-channel"), ROUTES):
                with self.subTest(port=port):
                    self.assertEqual(reads[port], {"current": "Original", "choices": ["Original", "Alternate"]})
                    route = ("track", "route", *selection, "--port", port, "--value")
                    self.repeat(server, *route, "Alternate", code="invalid_route", invalid=(*route, "Unavailable"))
                    self.assertEqual(self.call(*routing)["routing"][port]["current"], "Alternate")
                    expected.append((f"/live/track/set/{field}", (0, "Alternate")))
            self.assertEqual(server.tracks[1], sentinel)
            self.assertEqual(server.writes, expected)

    def test_mix_diff_and_recall_reject_stale_and_malformed_snapshots(self):
        with tempfile.TemporaryDirectory() as directory, AbletonOSCDouble(self.listener) as server:
            snapshot = self.call("mix", "snapshot")["snapshot"]
            self.assertEqual([track["name"] for track in snapshot["tracks"]], ["Drums", "Audio"])
            server.next("/live/track/get/solo", backend_error)
            self.call("mix", "snapshot", code="abletonosc_error")
            path = Path(directory) / "snapshot.json"
            compare = ("mix", "diff", "--snapshot", path)
            recall = ("mix", "recall", "--snapshot", path)
            for data, error in (({"version": True, "tracks": []}, "invalid_snapshot"),
                                ({"version": 1, "tracks": [{"name": "Drums"}]}, "invalid_snapshot"),
                                ({"version": 1, "tracks": snapshot["tracks"][::-1]}, "snapshot_target_mismatch")):
                path.write_text(json.dumps(data), encoding="utf-8")
                for args in compare, recall:
                    self.call(*args, code=error)
            self.assertEqual(server.writes, [])
            snapshot["tracks"][0]["panning"] = -0.5
            path.write_text(json.dumps(snapshot), encoding="utf-8")
            change, = self.call(*compare)["changes"]
            self.assertEqual(change, {"track_index": 1, "track": "Drums", "property": "panning", "before": 0.0, "after": -0.5})
            self.assertEqual(self.call(*recall, "--dry-run")["changes"], [change])
            self.assertEqual(server.writes, [])
            self.assertEqual(self.call(*recall)["changes"], [change])
            self.assertEqual(self.call(*compare)["changes"], [])
            self.assertEqual(self.call("mix", "snapshot")["snapshot"], snapshot)
            self.assertEqual(server.writes, [("/live/track/set/panning", (0, -0.5))])

    def test_populated_device_parameters_and_arrangement(self):
        with AbletonOSCDouble(self.listener) as server:
            param = {"name": "Gain", "value": 0.5, "min": 0.0, "max": 1.0, "is_quantized": False}
            other = {"name": "Mute", "value": 0, "min": 0, "max": 1, "is_quantized": True}
            server.tracks[0]["devices"] = [{"name": "Utility", "parameters": [param, other]},
                                           {"name": "EQ", "parameters": []}]
            server.tracks[0]["arrangement"] = [{"name": "Pickup", "start_time": 7.5, "length": 0.5},
                                               {"name": "Verse", "start_time": 8.0, "length": 16.0}]
            select = ("--track", "Drums")
            self.assertEqual(self.call("device", "list", *select)["devices"],
                             [{"name": "Utility", "device": 1}, {"name": "EQ", "device": 2}])
            self.call("device", "list", "--track-index", 3, code="track_not_found")
            self.assertEqual(self.call("device", "parameters", *select, "--device", 1)["parameters"],
                             [dict(param, parameter=1), dict(other, parameter=2)])
            self.call("device", "parameters", *select, "--device", 0, code="usage")
            args = ("device", "set", *select, "--device", 1, "--parameter", 1, "--value")
            for value in 0.0, 1.0:
                self.assertEqual(self.repeat(server, *args, value, invalid=(*args, 1.5))["observed"], value)
            self.assertEqual(param["value"], 1.0)
            self.assertEqual(other["value"], 0)
            clips = self.call("arrangement", "list", *select)
            self.assertEqual(clips["time_basis"], "song_beats")
            self.assertEqual(clips["clips"], [{"name": "Pickup", "start_beat": 7.5, "length_beats": 0.5},
                                             {"name": "Verse", "start_beat": 8.0, "length_beats": 16.0}])
            self.call("arrangement", "list", "--track-index", 3, code="track_not_found")
            self.assertEqual(self.call("arrangement", "locators"), {"time_basis": "song_beats",
                             "locators": [{"name": "Intro", "beat": 0}, {"name": "Break", "beat": 32}]})
            server.locators = ("Broken",)
            self.call("arrangement", "locators", code="unexpected_reply")
            self.assertEqual(server.writes, [("/live/device/set/parameter/value", (0, 0, 0, value)) for value in (0.0, 1.0)])

    def test_locator_rename_checks_identity_and_reads_back_without_retry(self):
        with AbletonOSCDouble(self.listener) as server:
            locator_list = "/live/song/get/cue_points"
            rename = "/live/song/cue_point/set/name"
            args = ("arrangement", "rename-locator", "--beat", 32, "--from-name", "Break", "--name", "Breakdown")
            self.assertEqual(self.call(*args, "--dry-run"), {
                "status": "dry_run", "time_basis": "song_beats", "beat": 32, "before": "Break", "after": "Breakdown",
            })
            bad_name = ("arrangement", "rename-locator", "--beat", 32, "--from-name", "Intro", "--name", "New")
            self.call(*bad_name, code="locator_target_mismatch")
            self.call("arrangement", "rename-locator", "--beat", "nan", "--from-name", "Break",
                      "--name", "Breakdown", code="usage")
            unchanged = ("arrangement", "rename-locator", "--beat", 32, "--from-name", "Break", "--name", "Break")
            self.assertEqual(self.call(*unchanged)["status"], "verified")
            server.next(locator_list, lambda *_: ("Intro", 0.0, "Inserted", 16.0, "Break", 32.0), offset=2)
            self.call(*args, code="set_changed")
            self.assertEqual(server.writes, [])

            server.next(locator_list, dropped, offset=3)
            result = self.call(*args, code="write_unverified")
            self.assertEqual(result["error"]["cause"], "timeout")
            self.assertEqual(self.call("arrangement", "locators")["locators"],
                             [{"name": "Intro", "beat": 0}, {"name": "Breakdown", "beat": 32}])
            self.assertEqual(server.writes, [(rename, (1, "Breakdown"))])

            restore = ("arrangement", "rename-locator", "--beat", 32, "--from-name", "Breakdown", "--name", "Break")
            self.assertEqual(self.call(*restore)["status"], "verified")
            self.assertEqual(server.writes, [(rename, (1, "Breakdown")), (rename, (1, "Break"))])
            server.next(rename, dropped)
            result = self.call(*args, code="verification_failed")
            self.assertEqual(result["error"]["observed"][1], {"name": "Break", "beat": 32})
            self.assertEqual(server.writes[-1], (rename, (1, "Breakdown")))
            self.assertEqual(len(server.writes), 3)

    def test_transport_reads_writes_and_partial_loop(self):
        with AbletonOSCDouble(self.listener) as server:
            self.assertFalse(self.call("transport", "status")["is_playing"])
            server.next("/live/song/get/loop", backend_error)
            self.call("transport", "status", code="abletonosc_error")
            for verb, expected in (("play", True), ("stop", False)):
                endpoint = f"/live/song/{'start' if expected else 'stop'}_playing"
                server.next(endpoint, dropped)
                self.call("transport", verb, code="write_unverified")
                self.assertEqual(self.call("transport", verb)["is_playing"], expected)
                if expected:
                    self.call("transport", "seek", "--beat", 16, code="transport_running")
            loop = ("transport", "loop")
            self.assertEqual(self.call(*loop)["loop_length"], 4)
            changes = (*loop, "--start", 8, "--length", 2, "--enabled")
            writes = [("/live/song/start_playing", ())] * 2 + [("/live/song/stop_playing", ())] * 2
            self.assertEqual(self.call(*changes, "--dry-run")["status"], "dry_run")
            self.call(*loop, "--length", 0, code="usage")
            self.assertEqual(server.writes, writes)
            server.next("/live/song/get/loop_length", dropped, offset=2)
            error = self.call(*changes, code="write_unverified")["error"]
            self.assertEqual([step["property"] for step in error["completed"]], ["loop_start"])
            self.assertEqual(error["unresolved"], "loop_length")
            self.assertEqual(self.call(*loop), {"time_basis": "song_beats", "loop_start": 8.0, "loop_length": 2.0, "loop": False})
            self.assertEqual(self.call(*loop, "--enabled")["status"], "verified")
            self.call("transport", "launch-scene", "--scene", 0, code="invalid_scene")
            self.assertEqual(self.call("transport", "launch-scene", "--scene", 3)["status"], "sent")
            self.assertEqual(self.call("track", "stop-clips", "--track-index", 2)["status"], "sent")
            self.call("track", "stop-clips", "--track-index", 3, code="track_not_found")
            self.assertEqual(server.writes, writes + [("/live/song/set/loop_start", (8.0,)),
                                                     ("/live/song/set/loop_length", (2.0,)), ("/live/song/set/loop", (True,)),
                                                     ("/live/scene/fire", (2,)), ("/live/track/stop_all_clips", (1,))])
