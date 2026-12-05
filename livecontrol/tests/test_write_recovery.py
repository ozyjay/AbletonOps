from copy import deepcopy
import json
from pathlib import Path
import tempfile

from support import (ADD, CLEAR, COPY, CREATE, NOTES, OCCUPIED, REMOVE, SCENE_NAMES, TRACK_NAMES,
                     AbletonOSCDouble, CLIHarness, backend_error, dropped)


SOURCE = (0, 0)
TARGET = (0, 1)
SENTINEL = (0, 2)
OTHER_NOTE = (72, 2.0, 0.5, 61, False)


class WriteRecovery(CLIHarness):
    def fixture(self, server):
        server.clips[SENTINEL] = (8.0, [OTHER_NOTE])
        return server.clip_state(SENTINEL)

    def test_create_rechecks_occupancy_inside_apply(self):
        with AbletonOSCDouble(self.listener) as server:
            sentinel = self.fixture(server)
            original = server.clip_state(SOURCE)

            def other_editor(double, args):
                double.clips[TARGET] = (8.0, [OTHER_NOTE])
                return (*args, True)

            server.next(OCCUPIED, other_editor, offset=2)
            self.create(code="occupied_slot")
            self.assertEqual(server.writes, [])
            self.assertEqual(server.clips[TARGET], (8.0, [OTHER_NOTE]))
            self.assertEqual(server.clip_state(SOURCE), original)
            self.assertEqual(server.clip_state(SENTINEL), sentinel)

    def test_create_separates_lost_insertion_from_lost_read(self):
        for applied in (False, True):
            with self.subTest(applied=applied), AbletonOSCDouble(self.listener) as server:
                sentinel = self.fixture(server)
                source = server.clip_state(SOURCE)
                if applied:
                    server.next(NOTES, dropped, offset=2)
                    code = "insertion_unverified"
                else:
                    server.next(ADD, dropped)
                    code = "verification_failed"
                error = self.create(code=code)["error"]
                self.assertEqual(error["slot_state"], "occupied")
                observed = self.call("clip", "read", "--track", "Drums", "--scene", "2")["clip"]
                self.assertEqual(len(observed["notes"]), 12 if applied else 0)
                self.assertEqual(observed["length_beats"], 8)
                self.assertEqual([address for address, _ in server.writes], [CREATE, ADD])
                self.assertEqual(server.clip_state(SOURCE), source)
                self.assertEqual(server.clip_state(SENTINEL), sentinel)

    def test_duplicate_rejects_changed_source_or_newly_occupied_destination(self):
        for changed_source in (False, True):
            with self.subTest(changed_source=changed_source), AbletonOSCDouble(self.listener) as server:
                sentinel = self.fixture(server)
                original = server.clip_state(SOURCE)

                def other_editor(double, args):
                    if changed_source:
                        double.clips[SOURCE][1].append(OTHER_NOTE)
                    else:
                        double.clips[TARGET] = (8.0, [OTHER_NOTE])
                    return double.scenes

                server.next(SCENE_NAMES, other_editor, offset=2)
                self.call("clip", "duplicate", "--track", "Drums", "--from-scene", "1", "--to-scene", "2",
                          code="set_changed" if changed_source else "occupied_slot")
                self.assertIsNotNone(server.clip_state(SOURCE))
                self.assertEqual(server.clip_state(SOURCE) == original, not changed_source)
                self.assertEqual(TARGET in server.clips, not changed_source)
                self.assertEqual(server.clip_state(SENTINEL), sentinel)
                self.assertEqual(server.writes, [])

    def test_move_never_clears_a_mismatched_or_replaced_copy(self):
        for track, corrupt_field in (("Drums", "length"), ("Audio", "file_path"), ("Drums", "replacement")):
            with self.subTest(track=track, field=corrupt_field), AbletonOSCDouble(self.listener) as server:
                sentinel = self.fixture(server)
                index = server.names.index(track)
                source, target = (index, 0), (index, 1)
                original = server.clip_state(source)

                def corrupt_copy(double, args):
                    if corrupt_field == "length":
                        double.clips[target] = (8.0, double.clips[target][1])
                    else:
                        double.clip_values[target]["file_path"] = "different.wav"

                def replace_copy(double, args):
                    double.clips[target] = (8.0, [OTHER_NOTE])
                    return double.scenes

                if corrupt_field == "replacement":
                    server.next(SCENE_NAMES, replace_copy, offset=3)
                else:
                    server.next(COPY, corrupt_copy, after_apply=True)
                self.call("clip", "move", "--track", track, "--from-scene", "1", "--to-scene", "2",
                          code="move_unverified" if corrupt_field == "replacement" else "duplicate_unverified")
                self.assertEqual(server.writes, [(COPY, (*source, *target))])
                self.assertEqual(server.clip_state(source), original)
                self.assertIsNotNone(server.clip_state(target))
                self.assertEqual(server.clip_state(SENTINEL), sentinel)

    def test_duplicate_lost_command_and_lost_verification(self):
        for applied in (False, True):
            with self.subTest(applied=applied), AbletonOSCDouble(self.listener) as server:
                sentinel = self.fixture(server)
                original = server.clip_state(SOURCE)
                if applied:
                    server.next(OCCUPIED, dropped, offset=5)
                else:
                    server.next(COPY, dropped)
                error = self.call("clip", "duplicate", "--track", "Drums", "--from-scene", "1", "--to-scene", "2",
                                  code="duplicate_unverified")["error"]
                self.assertEqual(error["slot_state"], "occupied" if applied else "empty")
                self.assertEqual(server.writes, [(COPY, (*SOURCE, *TARGET))])
                self.assertEqual(server.clip_state(SOURCE), original)
                self.assertEqual(server.clip_state(TARGET), original if applied else None)
                self.assertEqual(server.clip_state(SENTINEL), sentinel)

    def test_move_reports_completed_copy_when_clear_is_uncertain(self):
        for applied in (False, True):
            with self.subTest(applied=applied), AbletonOSCDouble(self.listener) as server:
                sentinel = self.fixture(server)
                original = server.clip_state(SOURCE)
                if applied:
                    server.next(OCCUPIED, dropped, offset=8)
                else:
                    server.next(CLEAR, dropped)
                error = self.call("clip", "move", "--track", "Drums", "--from-scene", "1", "--to-scene", "2",
                                  code="move_unverified")["error"]
                self.assertEqual((error["completed"], error["unresolved"]), (["duplicate"], "clear_source"))
                self.assertEqual(error["source_state"], "empty" if applied else "occupied")
                self.assertEqual(error["destination_state"], "occupied")
                self.assertEqual(server.writes, [(COPY, (*SOURCE, *TARGET)), (CLEAR, SOURCE)])
                self.assertEqual(server.clip_state(TARGET), original)
                self.assertEqual(server.clip_state(SOURCE), None if applied else original)
                self.assertEqual(server.clip_state(SENTINEL), sentinel)

    def test_clear_preview_success_and_lost_verification(self):
        for fault in (None, "command", "reply"):
            with self.subTest(fault=fault), AbletonOSCDouble(self.listener) as server:
                sentinel = self.fixture(server)
                before = server.clip_state(SOURCE)
                args = ("clip", "clear", "--track", "Drums", "--scene", "1")
                self.assertEqual(self.call(*args, "--dry-run")["status"], "dry_run")
                self.assertEqual(server.writes, [])
                if fault == "command":
                    server.next(CLEAR, dropped)
                if fault == "reply":
                    server.next(OCCUPIED, dropped, offset=3)
                if fault:
                    error = self.call(*args, code="clear_unverified")["error"]
                    self.assertEqual(error["slot_state"], "empty" if fault == "reply" else "occupied")
                else:
                    self.assertEqual(self.call(*args)["status"], "verified")
                    self.call(*args, code="empty_slot")
                self.assertEqual(server.clip_state(SOURCE), before if fault == "command" else None)
                self.assertEqual(server.clip_state(SENTINEL), sentinel)
                self.assertEqual(server.writes, [(CLEAR, SOURCE)])

    def test_shift_stops_at_uncertain_removal_or_insertion(self):
        chord = [(60, 1.0, 0.5, 80, False), (64, 1.125, 0.5, 81, True)]
        sustained = (50, 0.0, 3.0, 100, False)
        following = (70, 3.0, 0.5, 70, False)
        for stage in (REMOVE, ADD):
            for applied in (False, True):
                with self.subTest(stage=stage, applied=applied), AbletonOSCDouble(self.listener) as server:
                    sentinel = self.fixture(server)
                    server.clips[SOURCE] = (8.0, [sustained, *chord, following])
                    bounds = server.clip_state(SOURCE)[2]
                    if applied:
                        server.next(NOTES, dropped, offset=3 if stage == REMOVE else 4)
                    else:
                        server.next(stage, dropped)
                    error = self.call("clip", "shift", "--track", "Drums", "--scene", "1", "--chord", "2",
                                      "--beats", "1", code="shift_unverified")["error"]
                    self.assertEqual(error["unresolved"], "remove_notes" if stage == REMOVE else "insert_notes")
                    self.assertEqual(error["observed"]["playback_region"], bounds)
                    expected = [sustained, following]
                    if stage == REMOVE and not applied:
                        expected += chord
                    if stage == ADD and applied:
                        expected += [(p, start + 1, d, v, m) for p, start, d, v, m in chord]
                    self.assertCountEqual([tuple(note.values()) for note in error["observed"]["clip"]["notes"]], expected)
                    self.assertCountEqual(server.clips[SOURCE][1], expected)
                    self.assertEqual(server.clip_state(SENTINEL), sentinel)
                    self.assertEqual([address for address, _ in server.writes], [REMOVE] if stage == REMOVE else [REMOVE, ADD])

    def test_marker_edit_stops_after_uncertain_setter(self):
        steps = [("loop_end", 6.0), ("loop_start", 1.0), ("end_marker", 6.0), ("start_marker", 1.0), ("looping", True)]
        for index, (field, _) in enumerate(steps):
            setter = f"/live/clip/set/{field}"
            completed = [key for key, _ in steps[:index]]
            for applied in (False, True):
                with self.subTest(setter=setter, applied=applied), AbletonOSCDouble(self.listener) as server:
                    sentinel = self.fixture(server)
                    server.clip_state(SOURCE)
                    server.regions[SOURCE]["looping"] = False
                    original = server.clip_state(SOURCE)

                    def lose_reply(double, args):
                        double.next(setter.replace("/set/", "/get/"), dropped)

                    server.next(setter, lose_reply if applied else dropped, after_apply=applied)
                    error = self.call("clip", "playback-region", "--track", "Drums", "--scene", "1", "--start", "1",
                                      "--end", "6", "--loop-start", 1, "--loop-end", 6, "--looping",
                                      code="playback_region_unverified")["error"]
                    self.assertEqual(error["completed"], completed)
                    self.assertEqual(error["unresolved"], field)
                    observed = error["observed"]
                    self.assertEqual(observed["playback_region"], original[2] | dict(steps[:index + int(applied)]))
                    self.assertEqual(server.clip_state(SOURCE)[:2], original[:2])
                    self.assertEqual(server.clip_state(SENTINEL), sentinel)
                    self.assertEqual(server.writes, [(f"/live/clip/set/{key}", (0, 0, value)) for key, value in steps[:index + 1]])

    def test_shift_reports_unknown_when_both_verification_and_observation_are_lost(self):
        with AbletonOSCDouble(self.listener) as server:
            server.clips[SOURCE] = (8.0, [OTHER_NOTE])
            sentinel = self.fixture(server)
            server.next(NOTES, dropped, offset=3)
            server.next(NOTES, dropped, offset=4)
            error = self.call("clip", "shift", "--track", "Drums", "--scene", 1, "--beats", 1,
                              code="shift_unverified")["error"]
            self.assertIsNone(error["observed"])
            self.assertEqual(error["unresolved"], "remove_notes")
            self.assertEqual(server.clips[SOURCE][1], [])
            self.assertEqual(server.clip_state(SENTINEL), sentinel)
            self.assertEqual([address for address, _ in server.writes], [REMOVE])

    def test_each_playback_marker_previews_rejects_and_reads_back(self):
        with AbletonOSCDouble(self.listener) as server:
            sentinel = self.fixture(server)
            original = server.clip_state(SOURCE)
            args = ("clip", "playback-region", "--track", "Drums", "--scene", 1)
            options = (("--start", 1, "--start", 4), ("--end", 6, "--end", 0),
                       ("--loop-start", 1, "--loop-start", 4), ("--loop-end", 6, "--loop-end", 0))
            for option, _, bad, invalid in options:
                with self.subTest(option=option):
                    self.call(*args, bad, invalid, code="invalid_region")
            self.call(*args, "--looping=false", code="usage")
            changes = tuple(value for row in options for value in row[:2]) + ("--no-looping",)
            preview = self.call(*args, *changes, "--dry-run")
            self.assertEqual(preview["before"], original[2])
            self.assertEqual(server.writes, [])
            result = self.call(*args, *changes)
            self.assertEqual(result["status"], "verified")
            state = server.clip_state(SOURCE)
            self.assertEqual(state[:2], original[:2])
            self.assertEqual(state[2], preview["after"])
            self.assertEqual(server.clip_state(SENTINEL), sentinel)
            self.assertEqual(server.writes, [(f"/live/clip/set/{field}", (0, 0, value)) for field, value in
                                             (("looping", False), ("loop_end", 6.0), ("loop_start", 1.0),
                                              ("end_marker", 6.0), ("start_marker", 1.0))])

    def test_marker_final_read_loss_or_changed_notes_reports_observation(self):
        for fault in ("lost read", "changed notes"):
            with self.subTest(fault=fault), AbletonOSCDouble(self.listener) as server:
                sentinel = self.fixture(server)
                address = "/live/clip/set/end_marker"

                def final_fault(double, args):
                    if fault == "lost read":
                        double.next(NOTES, dropped)
                    else:
                        double.clips[SOURCE][1].append(OTHER_NOTE)

                server.next(address, final_fault, after_apply=True)
                error = self.call("clip", "playback-region", "--track", "Drums", "--scene", 1, "--end", 6,
                                  code="playback_region_unverified")["error"]
                self.assertEqual(error["completed"], ["end_marker"])
                self.assertEqual(error["unresolved"], "read_back")
                self.assertEqual(error["observed"]["playback_region"]["end_marker"], 6.0)
                self.assertEqual(len(error["observed"]["clip"]["notes"]), 1 if fault == "lost read" else 2)
                self.assertEqual(server.clip_state(SENTINEL), sentinel)
                self.assertEqual(server.writes, [(address, (0, 0, 6.0))])

    def test_structure_aborts_on_changed_order_and_reports_lost_reply(self):
        for resource, endpoint, select, attribute in (
            ("track", TRACK_NAMES, ("--track", "Drums"), "names"),
            ("scene", SCENE_NAMES, ("--scene", "1"), "scenes"),
        ):
            for action in ("create", "duplicate", "delete", "set"):
                for fault in ("reorder", "lost reply"):
                    with self.subTest(resource=resource, action=action, fault=fault), AbletonOSCDouble(self.listener) as server:
                        before = getattr(server, attribute)
                        args = (resource, action, *(() if action == "create" else select))
                        if action == "create" and resource == "track":
                            args += ("--kind", "midi")
                        if action == "set":
                            args += ("--property", "color", "--value", "123")
                        self.assertEqual(self.call(*args, "--dry-run")["status"], "dry_run")
                        self.assertEqual(server.writes, [])

                        def reorder(double, args):
                            changed = tuple(reversed(before))
                            setattr(double, attribute, changed)
                            return changed

                        index = 0 if action != "create" else -1
                        setter = f"/live/{resource}/set/color"
                        method = f"{action}_{resource}" if args[-1] != "midi" else "create_midi_track"
                        write = (setter, (index, 123)) if action == "set" else (f"/live/song/{method}", (index,))
                        if fault == "reorder":
                            server.next(endpoint, reorder, offset=2)
                            self.call(*args, code="set_changed")
                            self.assertEqual(server.writes, [])
                            self.assertEqual(getattr(server, attribute), tuple(reversed(before)))
                        else:
                            def lose_verification(double, args):
                                read = setter.replace("/set/", "/get/") if action == "set" else endpoint
                                double.next(read, dropped)

                            server.next(write[0], lose_verification, after_apply=True)
                            self.call(*args, code="write_unverified")
                            self.assertEqual(server.writes, [write])
                            after = getattr(server, attribute)
                            if action == "delete":
                                self.assertEqual(after, before[1:])
                            elif action == "duplicate":
                                self.assertEqual(after, (before[0], f"{before[0]} copy", *before[1:]))
                            elif action == "create":
                                self.assertEqual(after[:-1], before)
                            else:
                                values = server.tracks if resource == "track" else server.scene_values
                                self.assertEqual([entry["color"] for entry in values], [123] + [0] * (len(before) - 1))

    def test_recall_stops_at_track_two_and_previews_repair_from_observed_values(self):
        for applied in (False, True):
            with self.subTest(applied=applied), tempfile.TemporaryDirectory() as directory, AbletonOSCDouble(self.listener) as server:
                server.names += ("Sentinel",)
                server.tracks.append(server.track_defaults("Sentinel"))
                sentinel = deepcopy(server.tracks[2])
                snapshot = self.call("mix", "snapshot")["snapshot"]
                original = deepcopy(snapshot)
                snapshot["tracks"][0]["volume"] = 0.5
                snapshot["tracks"][1].update(volume=0.25, mute=True)
                path = Path(directory) / "mix.json"
                path.write_text(json.dumps(snapshot), encoding="utf-8")
                args = ("mix", "recall", "--snapshot", path)
                self.assertEqual(len(self.call(*args, "--dry-run")["changes"]), 3)
                self.assertEqual(server.writes, [])
                setter = "/live/track/set/volume"

                def lose_reply(double, args):
                    double.next("/live/track/get/volume", backend_error)

                server.next(setter, lose_reply if applied else dropped, offset=2, after_apply=applied)
                error = self.call(*args, code="write_unverified" if applied else "verification_failed")["error"]
                self.assertEqual([step["track"] for step in error["completed"]], ["Drums"])
                self.assertEqual(error["unresolved"]["track"], "Audio")
                current = self.call("mix", "snapshot")["snapshot"]
                self.assertEqual([item["volume"] for item in current["tracks"]], [0.5, 0.25 if applied else 0.75, 0.75])
                path.write_text(json.dumps(original), encoding="utf-8")
                repair = self.call(*args, "--dry-run")["changes"]
                self.assertEqual([step["before"] for step in repair], [0.5, 0.25] if applied else [0.5])
                self.assertEqual(server.tracks[2], sentinel)
                self.assertEqual(server.writes, [(setter, (0, 0.5)), (setter, (1, 0.25))])
