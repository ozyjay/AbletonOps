import ast
from contextlib import contextmanager
from pathlib import Path
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from livecontrol import osc
from livecontrol.backend import SlotRef
from livecontrol.backends import open_backend
from livecontrol.cli import parser, run
from livecontrol.errors import LiveControlError
from livecontrol.notes import Clip, Note
from livecontrol.session import Session

from memory_backend import MemoryBackend
from support import ADD, CLEAR, COPY, CREATE, NOTES, OCCUPIED, REMOVE, SCENE_NAMES, AbletonOSCDouble, CLIHarness, dropped


SOURCE, TARGET, NEIGHBOR = (SlotRef(0, scene) for scene in range(3))
HIT = Note(127, 1.0, 0.5, 66.5, True)
ADJACENT = Note(60, 1.25, 0.75, 80.0, False)
PHRASE = Clip(4.0, (HIT, HIT, ADJACENT))
SENTINEL = Clip(4.0, (ADJACENT,))
WRITES = {
    "create_clip": CREATE, "add_notes": ADD, "remove_notes": REMOVE, "copy_clip": COPY, "clear_clip": CLEAR,
    "launch_clip": "/live/clip/fire",
    "set_clip_property:loop_end": "/live/clip/set/loop_end",
    "set_clip_property:loop_start": "/live/clip/set/loop_start",
    "set_clip_property:end_marker": "/live/clip/set/end_marker",
    "set_track_property:volume": "/live/track/set/volume",
    "set_track_property:panning": "/live/track/set/panning",
}
READS = {"read_midi": NOTES, "scene_names": SCENE_NAMES, "slot_occupied": OCCUPIED,
         "track_property:panning": "/live/track/get/panning"}


def observation_lost():
    raise LiveControlError("timeout", "Scripted observation timeout.")


class BackendContract(CLIHarness):
    @contextmanager
    def fixture(self, kind):
        if kind == "memory":
            memory = MemoryBackend()
            memory.seed_clip(SOURCE, PHRASE)
            memory.seed_clip(NEIGHBOR, SENTINEL)
            with memory.connect(0.05) as backend:
                yield Session(backend), memory
        else:
            with (
                AbletonOSCDouble(self.listener) as wire,
                patch.multiple(osc, COMMAND_PORT=self.listener.getsockname()[1], REPLY_PORT=0),
                open_backend(0.05) as backend,
            ):
                wire.names = ("Drums",)
                wire.clips = {slot: (clip.length_beats, list(clip.notes))
                              for slot, clip in ((SOURCE, PHRASE), (NEIGHBOR, SENTINEL))}
                yield Session(backend), wire

    def assert_writes(self, state, *operations):
        names = operations if isinstance(state, MemoryBackend) else tuple(WRITES[op] for op in operations)
        self.assertEqual(tuple(op for op, _ in state.writes), names)

    def lose(self, state, operation, *, offset=1):
        if isinstance(state, MemoryBackend):
            effect = (lambda: None) if operation in WRITES else observation_lost
            state.next(operation, effect, offset=offset)
        else:
            state.next((WRITES | READS)[operation], dropped, offset=offset)

    def assert_notes(self, session, slot, clip):
        observed = session.read("Drums", slot.scene + 1)["clip"]
        self.assertEqual(observed["length_beats"], clip.length_beats)
        self.assertCountEqual(observed["notes"], clip.musical_payload()["notes"])

    def test_create_preflights_both_writes_and_preserves_duplicate_notes(self):
        for kind in ("memory", "osc"):
            with self.subTest(kind=kind), self.fixture(kind) as (session, state):
                oversized = Clip(4.0, (HIT,) * 5000)
                for dry_run in (True, False):
                    with self.assertRaises(LiveControlError) as error:
                        session.create("Drums", 2, oversized, dry_run)
                    self.assertEqual(error.exception.code, "note_limit" if kind == "memory" else "packet_too_large")
                    self.assert_writes(state)
                self.assertEqual(session.create("Drums", 2, PHRASE, True)["status"], "dry_run")
                self.assert_writes(state)
                self.assertEqual(session.create("Drums", 2, PHRASE, False)["status"], "verified")
                self.assert_writes(state, "create_clip", "add_notes")
                self.assert_notes(session, TARGET, PHRASE)
                self.assert_notes(session, SOURCE, PHRASE)
                self.assert_notes(session, NEIGHBOR, SENTINEL)
                if kind == "memory":
                    operations = [operation for operation, _ in state.calls]
                    self.assertLess(operations.index("prepare_add_notes"), operations.index("create_clip"))
                    self.assertLess(operations.index("read_midi"), operations.index("add_notes"))

    def test_create_stops_when_target_fills_or_scene_order_changes(self):
        for kind in ("memory", "osc"):
            for changed_order in (True, False):
                with self.subTest(kind=kind, changed_order=changed_order), self.fixture(kind) as (session, state):
                    if changed_order:
                        operation = "scene_names" if kind == "memory" else SCENE_NAMES
                        effect = lambda *_: ("Variation", "Source", "Blank")
                    elif kind == "memory":
                        operation = "slot_occupied"

                        def effect():
                            state.seed_clip(TARGET, SENTINEL)
                            return True
                    else:
                        operation = OCCUPIED

                        def effect(double, args):
                            double.clips[TARGET] = (SENTINEL.length_beats, list(SENTINEL.notes))
                            return (*args, True)
                    state.next(operation, effect, offset=2)
                    with self.assertRaises(LiveControlError) as error:
                        session.create("Drums", 2, PHRASE, False)
                    self.assertEqual(error.exception.code, "set_changed" if changed_order else "occupied_slot")
                    self.assert_writes(state)
                    if not changed_order:
                        self.assert_notes(session, TARGET, SENTINEL)
                    self.assert_notes(session, NEIGHBOR, SENTINEL)

    def test_lost_write_differs_from_applied_write_with_lost_read(self):
        for kind in ("memory", "osc"):
            for applied in (True, False):
                with self.subTest(kind=kind, applied=applied), self.fixture(kind) as (session, state):
                    if applied:
                        self.lose(state, "read_midi", offset=3)
                    else:
                        self.lose(state, "add_notes")
                    with self.assertRaises(LiveControlError) as error:
                        session.create("Drums", 2, PHRASE, False)
                    self.assertEqual(error.exception.code, "insertion_unverified" if applied else "verification_failed")
                    self.assertEqual(error.exception.details["slot_state"], "occupied")
                    self.assert_writes(state, "create_clip", "add_notes")
                    self.assert_notes(session, TARGET, PHRASE if applied else Clip(4.0, ()))
                    self.assert_notes(session, NEIGHBOR, SENTINEL)

    def test_create_stops_insertion_if_the_new_clip_or_scene_order_changes(self):
        for reorder, read_number in ((True, 1), (True, 2), (False, 1)):
            with self.subTest(reorder=reorder, read_number=read_number), self.fixture("memory") as (session, state):
                def after_empty_clip_read():
                    if reorder:
                        state.scenes[1], state.scenes[2] = state.scenes[2], state.scenes[1]
                        state.clips[TARGET], state.clips[NEIGHBOR] = state.clips[NEIGHBOR], state.clips[TARGET]
                    else:
                        state.seed_clip(TARGET, SENTINEL)
                    return Clip(PHRASE.length_beats, ())

                state.next("read_midi", after_empty_clip_read, offset=read_number)
                with self.assertRaises(LiveControlError) as error:
                    session.create("Drums", 2, PHRASE, False)
                self.assertEqual(error.exception.code, "insertion_unverified")
                self.assertEqual(error.exception.details["cause"], "set_changed" if reorder else "clip_mismatch")
                self.assertEqual(error.exception.details["slot_state"], "unknown")
                self.assert_writes(state, "create_clip")
                self.assert_notes(session, TARGET, SENTINEL)
                self.assert_notes(session, NEIGHBOR, Clip(PHRASE.length_beats, ()) if reorder else SENTINEL)

    def test_unhandled_clip_action_is_a_usage_error(self):
        args = parser().parse_args(["clip", "read", "--track", "Drums", "--scene", "2"])
        args.action = "future-action"
        backend = MemoryBackend()
        with self.assertRaises(LiveControlError) as error:
            run(args, backend.connect)
        self.assertEqual(error.exception.code, "usage")
        self.assert_writes(backend)

    def test_move_verifies_copy_before_clear_and_reports_partial_outcome(self):
        for kind in ("memory", "osc"):
            for failure, code in (("copy_clip", "duplicate_unverified"), ("clear_clip", "move_unverified")):
                with self.subTest(kind=kind, failure=failure), self.fixture(kind) as (session, state):
                    self.assertEqual(session.move("Drums", 1, 2, True)["status"], "dry_run")
                    self.assert_writes(state)
                    self.lose(state, failure)
                    with self.assertRaises(LiveControlError) as error:
                        session.move("Drums", 1, 2, False)
                    self.assertEqual(error.exception.code, code)
                    if failure == "copy_clip":
                        self.assert_writes(state, "copy_clip")
                        self.assertEqual(error.exception.details["slot_state"], "empty")
                    else:
                        self.assert_writes(state, "copy_clip", "clear_clip")
                        self.assertEqual(error.exception.details["completed"], ["duplicate"])
                        self.assertEqual(error.exception.details["source_state"], "occupied")
                        self.assertEqual(error.exception.details["destination_state"], "occupied")
                        self.assert_notes(session, TARGET, PHRASE)
                    self.assert_notes(session, SOURCE, PHRASE)
                    self.assert_notes(session, NEIGHBOR, SENTINEL)

    def test_shift_preserves_duplicates_five_note_fields_and_adjacent_onsets(self):
        for kind in ("memory", "osc"):
            with self.subTest(kind=kind), self.fixture(kind) as (session, state):
                options = {"chord": 1, "chord_window": 0.125}
                self.assertEqual(session.shift("Drums", 1, 0.5, True, **options)["status"], "dry_run")
                self.assert_writes(state)
                self.assertEqual(session.shift("Drums", 1, 0.5, False, **options)["status"], "verified")
                self.assert_writes(state, "remove_notes", "add_notes")
                moved = HIT._replace(start=1.5)
                self.assert_notes(session, SOURCE, Clip(4.0, (ADJACENT, moved, moved)))
                self.assert_notes(session, NEIGHBOR, SENTINEL)

    def test_partial_playback_region_edit_keeps_order_and_observes_notes(self):
        for kind in ("memory", "osc"):
            with self.subTest(kind=kind), self.fixture(kind) as (session, state):
                changes = {"loop_start": 1.0, "loop_end": 5.0}
                self.assertEqual(session.playback_region("Drums", 1, changes, True)["status"], "dry_run")
                self.assert_writes(state)
                self.lose(state, "set_clip_property:loop_start")
                with self.assertRaises(LiveControlError) as error:
                    session.playback_region("Drums", 1, changes, False)
                self.assertEqual(error.exception.code, "playback_region_unverified")
                self.assertEqual(error.exception.details["completed"], ["loop_end"])
                self.assertEqual(error.exception.details["unresolved"], "loop_start")
                observed = error.exception.details["observed"]["playback_region"]
                self.assertEqual((observed["loop_start"], observed["loop_end"]), (0.0, 5.0))
                self.assert_writes(state, "set_clip_property:loop_end", "set_clip_property:loop_start")
                self.assert_notes(session, SOURCE, PHRASE)
                self.assert_notes(session, NEIGHBOR, SENTINEL)

    def test_combined_marker_edit_accounts_for_live_length_change(self):
        for side_effect in (None, "length", "notes", "scene_order"):
            with self.subTest(side_effect=side_effect), self.fixture("memory") as (session, state):
                def extend_loop():
                    state.clips[SOURCE].update(loop_end=8.0, length=9.0 if side_effect == "length" else 8.0)
                    if side_effect == "notes":
                        state.clips[SOURCE]["notes"].append(ADJACENT)
                    if side_effect == "scene_order":
                        state.scenes.reverse()

                state.next("set_clip_property:loop_end", extend_loop)
                changes = {"loop_end": 8.0, "end_marker": 8.0}
                if side_effect is None:
                    result = session.playback_region("Drums", 1, changes, False)
                    self.assertEqual(result["status"], "verified")
                    self.assert_writes(state, "set_clip_property:loop_end", "set_clip_property:end_marker")
                    self.assert_notes(session, SOURCE, Clip(8.0, PHRASE.notes))
                else:
                    with self.assertRaises(LiveControlError) as error:
                        session.playback_region("Drums", 1, changes, False)
                    self.assertEqual(error.exception.code, "playback_region_unverified")
                    self.assertEqual(error.exception.details["completed"], ["loop_end"])
                    self.assertEqual(error.exception.details["unresolved"], "end_marker")
                    self.assertEqual(error.exception.details["cause"], "set_changed")
                    self.assert_writes(state, "set_clip_property:loop_end")

    def test_recall_stops_after_applied_change_loses_read_back(self):
        for kind in ("memory", "osc"):
            with self.subTest(kind=kind), self.fixture(kind) as (session, state):
                snapshot = {"version": 1, "tracks": [
                    {"name": "Drums", "volume": 0.5, "panning": 0.25, "mute": True, "solo": False}
                ]}
                self.assertEqual(session.mix_command("recall", snapshot, True)["status"], "dry_run")
                self.assert_writes(state)
                self.lose(state, "track_property:panning", offset=3)
                with self.assertRaises(LiveControlError) as error:
                    session.mix_command("recall", snapshot)
                self.assertEqual(error.exception.code, "write_unverified")
                self.assertEqual([change["property"] for change in error.exception.details["completed"]], ["volume"])
                self.assertEqual(error.exception.details["unresolved"]["property"], "panning")
                self.assert_writes(state, "set_track_property:volume", "set_track_property:panning")
                observed = session.mix_command("snapshot")["snapshot"]["tracks"][0]
                self.assertEqual(observed, snapshot["tracks"][0] | {"mute": False})
                self.assert_notes(session, NEIGHBOR, SENTINEL)

    def test_audition_queues_only_inside_the_bar_window_and_observes_playback(self):
        for kind in ("memory", "osc"):
            with self.subTest(kind=kind), self.fixture(kind) as (session, state):
                if kind == "memory":
                    state.seed_clip(TARGET, PHRASE)
                    position, playing = "song_property:current_song_time", "clip_property:is_playing"
                    for index, beat in enumerate((12.0, 16.75, 16.875), 1):
                        state.next(position, lambda value=beat: value, offset=index)
                    state.next(playing, lambda: False, offset=4)
                else:
                    state.clips[TARGET] = (PHRASE.length_beats, list(PHRASE.notes))
                    position, playing = "/live/song/get/current_song_time", "/live/clip/get/is_playing"
                    for index, beat in enumerate((12.0, 16.75, 16.875), 1):
                        state.next(position, lambda *_, value=beat: (value,), offset=index)
                    for index, flag in enumerate((True, True, True, False, True), 1):
                        state.next(playing, lambda _, slot, value=flag: (*slot, value), offset=index)
                    state.next("/live/clip/get/is_triggered", lambda _, slot: (*slot, False))
                clock = SimpleNamespace(now=0.0)

                def sleep(seconds):
                    clock.now += seconds

                with patch("livecontrol.session.time", SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep)):
                    self.assertEqual(session.audition("Drums", 1, 2, 2)["status"], "playing")
                self.assert_writes(state, "launch_clip", "launch_clip")
                target_launch = ("launch_clip", (TARGET,)) if kind == "memory" else (WRITES["launch_clip"], TARGET)
                trace = state.calls if kind == "memory" else state.packets
                self.assertEqual(sum(operation == position for operation, _ in trace[:trace.index(target_launch)]), 3)
                self.assertEqual(sum(operation == playing for operation, _ in trace[trace.index(target_launch):]), 2)


class BackendComposition(unittest.TestCase):
    def test_public_integration_reuses_one_backend_and_maps_one_based_positions(self):
        from livecontrol.integration import open_bridge
        from livecontrol.backends.abletonosc import AbletonOSC
        from unittest.mock import Mock
        connection = Mock(timeout=3)
        path, sample = Path("Fixture.als"), Path("Signal.wav")
        connection.request.side_effect = [("1", str(path)), ("2", ""), LiveControlError("timeout", "lost")]
        with patch("livecontrol.backends.abletonosc.Connection") as constructor:
            constructor.return_value.__enter__.return_value = connection
            with open_bridge() as bridge:
                self.assertEqual(bridge.saved_path(), path)
                with self.assertRaises(LiveControlError):
                    bridge.saved_path()
                with self.assertRaises(LiveControlError):
                    bridge.submit_sample("plan", path, 0, "Audio", 1, sample)
                self.assertIsNone(bridge.submit_sample("plan", path, 2, "Audio", 3, sample))
                connection.request.assert_called_with("/live/abletonops/load_sample", "plan", str(path),
                                                      1, "Audio", 2, str(sample))
                with patch.object(Session, "inspect", return_value={}), patch.object(Session, "clip_properties",
                                                                                       return_value={}) as audio:
                    self.assertEqual(bridge.inspect(), {})
                    self.assertEqual(bridge.audio(2, 3), {})
                    audio.assert_called_once_with(2, 3, "audio", None, None, False)
            constructor.return_value.__exit__.assert_called_once()
        with patch.object(AbletonOSC, "_extension", return_value={"revision": "old"}):
            with self.assertRaisesRegex(LiveControlError, "Update"):
                AbletonOSC(connection).preview_scene_placements([])

    def test_cli_injects_backend_and_closes_on_success_and_failure(self):
        backend = MemoryBackend()
        args = parser().parse_args(["--timeout", "0.5", "doctor", "--json"])
        self.assertEqual(run(args, backend.connect), {"status": "connected", "backend": "In memory"})
        self.assertEqual(backend.calls, [("open", (0.5,)), ("probe", ()), ("close", ())])
        backend.next("probe", observation_lost)
        with self.assertRaises(LiveControlError):
            run(args, backend.connect)
        self.assertFalse(backend.active)
        self.assertEqual(backend.calls[-3:], [("open", (0.5,)), ("probe", ()), ("close", ())])
        inventory = run(parser().parse_args(["inspect"]), backend.connect)
        self.assertEqual(inventory["tracks"][0]["slots"][0], {"scene": 1, "has_clip": False})
        self.assertEqual(backend.writes, [])

    def test_capabilities_stays_offline_with_an_injected_factory(self):
        def offline(_):
            self.fail("Offline commands must not open a backend.")

        self.assertEqual(run(parser().parse_args(["capabilities"]), offline)["target"]["backend"], "AbletonOSC")

    def test_application_modules_do_not_import_transport_or_encode_addresses(self):
        package = Path(__file__).resolve().parents[1] / "src" / "livecontrol"
        for name in ("backend", "cli", "session", "notes", "delivery"):
            path = package / f"{name}.py"
            nodes = tuple(ast.walk(ast.parse(path.read_text(encoding="utf-8"))))
            with self.subTest(module=name):
                for node in nodes:
                    if isinstance(node, ast.ImportFrom):
                        parts = (node.module or "").split(".") + [alias.name for alias in node.names]
                    elif isinstance(node, ast.Import):
                        parts = [part for alias in node.names for part in alias.name.split(".")]
                    else:
                        parts = []
                    self.assertTrue({"osc", "socket", "abletonosc"}.isdisjoint(parts), ast.dump(node))
                    if isinstance(node, ast.Constant) and isinstance(node.value, str):
                        self.assertFalse(node.value.startswith("/live/"), node.value)


class AbletonOSCAdapter(CLIHarness):
    def test_failed_probe_releases_the_production_adapter_reply_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reserve:
            reserve.bind((osc.HOST, 0))
            reply_port = reserve.getsockname()[1]
        args = parser().parse_args(["doctor"])
        with (
            AbletonOSCDouble(self.listener) as wire,
            patch.multiple(osc, COMMAND_PORT=self.listener.getsockname()[1], REPLY_PORT=reply_port),
        ):
            wire.next("/live/test", lambda *_: ("wrong",))
            with self.assertRaises(LiveControlError) as error:
                run(args)
            self.assertEqual(error.exception.code, "unexpected_reply")
            self.assertEqual(str(error.exception), "Unexpected AbletonOSC response to /live/test.")
            self.assertEqual(run(args), {"status": "connected", "backend": "AbletonOSC"})
            self.assertEqual(wire.packets, [("/live/test", ())] * 2)
            self.assertEqual(wire.writes, [])

    def test_malformed_observations_keep_endpoint_errors(self):
        with (
            AbletonOSCDouble(self.listener) as wire,
            patch.multiple(osc, COMMAND_PORT=self.listener.getsockname()[1], REPLY_PORT=0),
            open_backend(0.15) as backend,
        ):
            for address, read, reply in (
                ("/live/song/get/tempo", lambda: backend.song_property("tempo"), ()),
                ("/live/song/get/track_names", backend.track_names, (17,)),
                ("/live/song/get/track_data", lambda: backend.track_slot_flags(0), (7,)),
                ("/live/song/get/cue_points", backend.locators, ("Start",)),
                ("/live/song/get/cue_points", backend.locators, (3, 0.0)),
                ("/live/song/get/cue_points", backend.locators, ("Start", "beat")),
                (NOTES, lambda: backend.read_midi(SOURCE), (*SOURCE, 127, 1.0)),
                (NOTES, lambda: backend.read_midi(SOURCE), (*SOURCE, 128, 1.0, 0.5, 90.0, False)),
            ):
                with self.subTest(address=address, reply=reply):
                    wire.next(address, lambda *_: reply)
                    with self.assertRaises(LiveControlError) as error:
                        read()
                    self.assertEqual(error.exception.code, "unexpected_reply")
                    self.assertEqual(str(error.exception), f"Unexpected AbletonOSC response to {address}.")
            self.assertEqual(wire.writes, [])

    def test_parallel_arrangement_and_device_columns_must_match(self):
        with (
            AbletonOSCDouble(self.listener) as wire,
            patch.multiple(osc, COMMAND_PORT=self.listener.getsockname()[1], REPLY_PORT=0),
            open_backend(0.15) as backend,
        ):
            wire.tracks[0]["devices"] = [{"name": "Utility", "parameters": []}]
            for address, read, reply in (
                ("/live/device/get/parameters/value", lambda: backend.device_parameters(0, 0), (0, 0, 0.5)),
                ("/live/track/get/arrangement_clips/length", lambda: backend.arrangement_clips(0), (0, 4.0)),
            ):
                with self.subTest(address=address):
                    wire.next(address, lambda *_: reply)
                    with self.assertRaises(LiveControlError) as error:
                        read()
                    self.assertEqual(error.exception.code, "set_changed")
            self.assertEqual(wire.writes, [])
