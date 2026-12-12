from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import socket
import struct
import tempfile
import unittest
from unittest.mock import patch
import wave

from livecontrol import __version__
from livecontrol.cli import main
from livecontrol.notes import Note, same_notes
from livecontrol.osc import HOST
from support import ADD, COPY, CREATE, NOTES, OCCUPIED, SAMPLE, AbletonOSCDouble, CLIHarness, dropped


class CLI(CLIHarness):
    def test_version_prints_package_version_without_opening_backend(self):
        stdout, stderr = StringIO(), StringIO()
        with patch("livecontrol.cli.run") as run, redirect_stdout(stdout), redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as exit_status:
                main(["--version"])
        self.assertEqual(exit_status.exception.code, 0)
        self.assertEqual(stdout.getvalue(), f"livecontrol {__version__}\n")
        self.assertEqual(stderr.getvalue(), "")
        run.assert_not_called()

    def test_doctor_timeout_and_busy_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as busy:
            busy.bind((HOST, 0))
            self.env["LIVECONTROL_REPLY_PORT"] = str(busy.getsockname()[1])
            self.call("doctor", code="reply_port_busy")
        self.env["LIVECONTROL_REPLY_PORT"] = "0"
        result = self.call("doctor", code="timeout")
        self.assertIn("Control Surface", result["error"]["message"])

    def test_inspection_and_clip_errors(self):
        with AbletonOSCDouble(self.listener) as server:
            self.assertEqual(self.call("doctor")["status"], "connected")
            result = self.call("inspect")
            self.assertEqual(result["tempo_bpm"], 123.75)
            self.assertEqual(result["scenes"][1], {"scene": 2, "name": "Variation"})
            self.assertEqual(result["tracks"][0]["name"], "Drums")
            self.assertEqual(result["tracks"][0]["slots"][1], {"scene": 2, "has_clip": False})
            self.assertFalse(result["tracks"][1]["has_midi_input"])
            note = self.call("clip", "read", "--track", "Drums", "--scene", "1")["clip"]["notes"][0]
            self.assertEqual(note, {"pitch": 127, "start": -0.25, "duration": 0.125,
                                    "velocity": 66.5, "mute": True})
            self.call("clip", "read", "--track", "Audio", "--scene", "1", code="audio_clip")
            self.call("clip", "read", "--track", "Drums", "--scene", "2", code="empty_slot")
            self.call("clip", "read", "--track", "Other", "--scene", "1", code="track_not_found")
            self.call("clip", "read", "--track", "Drums", "--scene", "0", code="invalid_scene")
            self.call("clip", "read", "--track", "Drums", "--scene", "4", code="invalid_scene")
            self.call("clip", "create", "--track", "Audio", "--scene", "2", "--notes", str(SAMPLE),
                      code="not_midi_track")
            server.names = ("Drums", "Drums")
            self.call("clip", "read", "--track", "Drums", "--scene", "1", code="ambiguous_track")
            self.assertEqual(server.writes, [])

    def test_audition_requires_distinct_scenes(self):
        with AbletonOSCDouble(self.listener) as server:
            self.call("clip", "audition", "--track", "Drums", "--from-scene", "1",
                      "--to-scene", "1", code="usage")
            self.assertEqual(server.writes, [])

    def test_capabilities_are_available_without_live(self):
        result = self.call("capabilities")
        operations = {item["command"]: item for item in result["operations"]}
        self.assertIn("host_evidence", operations["clip create"])
        self.assertIn("host_evidence", operations["clip move"])
        self.assertIn("Fine pitch", operations["clip audio-set"]["host_evidence"]["scope"])
        self.assertIn("separate inspection", operations["song capture-midi"]["host_evidence"]["scope"].lower())
        self.assertNotIn("host_evidence", operations["transport loop"])

    def test_capabilities_rejects_invalid_timeout_with_json_usage(self):
        with AbletonOSCDouble(self.listener) as server:
            self.call("capabilities", timeout="nan", code="usage")
            self.assertEqual(server.packets, [])

    def test_find_diagnose_and_select_are_read_only(self):
        with AbletonOSCDouble(self.listener) as server:
            track = ("--track-index", "1")
            source = (*track, "--scene", "1")
            self.assertEqual(self.call("clip", "find-empty", *track)["ref"]["scene"], 2)
            self.call("clip", "find-empty", *track, "--from-scene", "4", code="no_empty_slot")
            diagnosis = self.call("clip", "diagnose", *source)
            self.assertEqual(diagnosis["first_note_beat"], -0.25)
            self.assertEqual(diagnosis["last_release_beat"], -0.125)
            self.assertEqual(diagnosis["notes_starting_before_region"], 1)
            self.assertEqual(len(self.call("clip", "select", *source, "--pitch", "127", "--muted")["notes"]), 1)
            self.assertEqual(self.call("clip", "select", *source, "--before-beat", "-0.25")["notes"], [])
            self.assertEqual(server.writes, [])

    def test_move_clears_only_after_destination_verification(self):
        args = ("clip", "move", "--track", "Drums", "--from-scene", "1", "--to-scene")
        with AbletonOSCDouble(self.listener) as server:
            self.assertEqual(self.call(*args, "2", "--dry-run")["status"], "dry_run")
            self.assertEqual(server.writes, [])
            def corrupt_copy(double, args):
                double.clips[args[2:]][1].clear()

            server.next(COPY, corrupt_copy, after_apply=True)
            self.call(*args, "2", code="duplicate_unverified")
            self.assertIn((0, 0), server.clips)
            self.assertEqual(len(server.writes), 1)
            original = server.clips[0, 0]
            self.assertEqual(self.call(*args, "3")["status"], "verified")
            self.assertEqual(server.clips[0, 2], original)
            self.assertNotIn((0, 0), server.clips)

    def test_seek_readback_and_locator_units(self):
        with AbletonOSCDouble(self.listener) as server:
            seek = ("transport", "seek", "--beat", "17.25")
            self.assertEqual(self.call(*seek, "--dry-run")["status"], "dry_run")
            self.assertEqual(server.writes, [])
            self.assertEqual(self.call(*seek)["observed"], 17.25)
            self.assertEqual(len(server.writes), 1)
            locators = self.call("arrangement", "locators")
            self.assertEqual(locators["time_basis"], "song_beats")
            self.assertEqual(locators["locators"][1], {"name": "Break", "beat": 32.0})

    def test_transform_previews_only_selected_notes_and_repeats_seed(self):
        args = ("--notes", str(SAMPLE), "--pitch", "42", "--from-beat", "0.25")
        preview = self.call("transform", "velocity", *args, "--amount", "-3")
        self.assertTrue(preview["changes"])
        self.assertTrue(all(change["before"]["pitch"] == 42
                            and change["before"]["velocity"] - change["after"]["velocity"] == 3
                            for change in preview["changes"]))
        humanize = ("transform", "humanize", *args, "--amount", "0.01", "--seed", "13")
        self.assertEqual(self.call(*humanize), self.call(*humanize))
        self.call("transform", "transpose", *args, "--amount", "100", code="transform_out_of_range")

    def test_inspect_stems_reports_pcm_metadata_and_rejects_misaligned_lengths(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("drums.wav", "bass.wav")]
            for path, frames in zip(paths, (480, 240)):
                with wave.open(str(path), "wb") as output:
                    output.setparams((2, 2, 48000, frames, "NONE", "not compressed"))
                    output.writeframes(bytes(frames * 4))
            args = ("delivery", "inspect-stems")
            result = self.call(*args, str(paths[0]), "--frames", "480", "--channels", "2")
            self.assertEqual(result["stems"][0]["duration_seconds"], 0.01)
            failure = self.call(*args, *map(str, paths), code="stem_mismatch")
            self.assertEqual(failure["error"]["mismatches"][0]["observed"], 240)

    def test_inspect_stems_rejects_bad_riff_and_float_and_accepts_extensible_pcm(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stem.wav"
            samples = bytes(12)
            pcm = struct.pack("<HHIIHH", 1, 2, 48000, 288000, 6, 24)
            extensible_pcm = (struct.pack("<H", 0xfffe) + pcm[2:] + struct.pack("<HHI", 22, 24, 3)
                              + bytes.fromhex("0100000000001000800000aa00389b71"))
            for fmt, riff_size, error in ((pcm, 36, "invalid_stem"),
                                           (struct.pack("<H", 3) + pcm[2:], None, "invalid_stem"),
                                           (extensible_pcm, None, None)):
                body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(samples)) + samples
                path.write_bytes(b"RIFF" + struct.pack("<I", riff_size or len(body)) + body)
                if error:
                    self.call("delivery", "inspect-stems", str(path), code=error)
                else:
                    result = self.call("delivery", "inspect-stems", str(path))
                    self.assertEqual(result["stems"][0]["bit_depth"], 24)

    def test_midi_export_writes_note_events_and_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "clip.json"
            source.write_text(json.dumps({"length_beats": 1, "notes": [
                {"pitch": 60, "start": 0, "duration": 0.125, "velocity": 90, "mute": False},
                {"pitch": 64, "start": 0, "duration": 0.125, "velocity": 90, "mute": True},
            ]}))
            output = Path(directory) / "clip.mid"
            args = ("delivery", "export-midi", "--notes", str(source), "--output", str(output))
            result = self.call(*args)
            self.assertEqual(result["muted_notes_omitted"], 1)
            self.assertEqual(result["duration_ticks"], 960)
            expected = bytes.fromhex("4d546864000000060000000103c04d54726b0000000d"
                                     "00903c5a78803c008648ff2f00")
            self.assertEqual(output.read_bytes(), expected)
            self.call(*args, code="io_error")
            self.assertEqual(output.read_bytes(), expected)

    def test_duplicate_uses_native_copy_once_per_empty_slot(self):
        with AbletonOSCDouble(self.listener) as server:
            for index, track in enumerate(server.names):
                args = ("clip", "duplicate", "--track", track, "--from-scene", "1", "--to-scene", "2")
                self.assertEqual(self.call(*args, "--dry-run")["status"], "dry_run")
                self.assertNotIn((index, 1), server.clips)
                self.assertEqual(self.call(*args)["status"], "verified")
                self.assertEqual(server.clips[index, 0], server.clips[index, 1])
                self.call(*args, code="occupied_slot")
            self.assertEqual(len(server.writes), 2)

    def test_shift_chord_and_inclusive_tail(self):
        with AbletonOSCDouble(self.listener) as server:
            server.clips[0, 0] = (8, [(60, t, 0.5, 80, False) for t in (0, 1, 1.125, 3)])
            args = ("clip", "shift", "--track", "Drums", "--scene", "1", "--beats", "1")
            self.assertEqual(self.call(*args, "--chord", "2", "--dry-run")["note_count"], 2)
            self.assertEqual(server.writes, [])
            self.call(*args, "--chord", "2")
            self.assertEqual(sorted(n[1] for n in server.clips[0, 0][1]), [0, 2, 2.125, 3])
            self.call(*args, "--from-beat", "2.125")
            self.assertEqual(sorted(n[1] for n in server.clips[0, 0][1]), [0, 2, 3.125, 4])

    def test_shift_previews_and_moves_notes_without_changing_bounds(self):
        with AbletonOSCDouble(self.listener) as server:
            server.clips[0, 0] = (4, [(36, 1, 0.25, 90, False), (42, 2, 0.5, 75, True)])
            shift = ("clip", "shift", "--track", "Drums", "--scene", "1", "--beats")
            read = ("clip", "read", "--track", "Drums", "--scene", "1")
            original = self.call(*read)
            preview = self.call(*shift, "-1", "--dry-run")
            self.assertEqual(preview["first_note_beat"], 0)
            self.assertEqual(self.call(*read), original)
            self.call(*shift, "2", code="shift_outside_region")
            self.assertEqual(server.writes, [])
            self.assertEqual(self.call(*shift, "-1")["status"], "verified")
            edited = self.call(*read)
            self.assertEqual(edited["playback_region"], original["playback_region"])
            self.assertEqual(edited["clip"]["length_beats"], original["clip"]["length_beats"])
            expected = [dict(note, start=note["start"] - 1) for note in original["clip"]["notes"]]
            self.assertCountEqual(edited["clip"]["notes"], expected)
            self.call(*shift, "1")
            self.assertCountEqual(self.call(*read)["clip"]["notes"], original["clip"]["notes"])

    def test_playback_region_preview_and_verified_edit_preserve_notes(self):
        with AbletonOSCDouble(self.listener) as server:
            read_args = ("clip", "read", "--track", "Drums", "--scene", "1")
            before = self.call(*read_args)
            self.assertEqual(before["first_note_beat"], -0.25)
            self.assertEqual(before["playback_region"]["end_marker"], 4)
            args = ("clip", "playback-region", "--track", "Drums", "--scene", "1")
            self.call(*args, "--start", "4", code="invalid_region")
            preview = self.call(*args, "--start", "1", "--no-looping", "--dry-run")
            self.assertEqual(preview["after"]["start_marker"], 1)
            self.assertFalse(preview["after"]["looping"])
            self.assertEqual(server.writes, [])
            result = self.call(*args, "--start", "1", "--no-looping")
            self.assertEqual(result["status"], "verified")
            self.assertTrue(result["notes_unchanged"])
            after = self.call(*read_args)
            self.assertEqual(after["clip"]["notes"], before["clip"]["notes"])
            self.assertEqual(after["playback_region"], preview["after"])

    def test_diff_counts_duplicates_edits_and_window_end(self):
        with AbletonOSCDouble(self.listener) as server:
            hit = (36, 0, 0.25, 100, False)
            server.clips[0, 0] = (16, [hit, hit, (42, 8, 0.25, 88, False)])
            server.clips[0, 2] = (8, [hit, (36, 0, 0.25, 90, False)])
            args = ("clip", "diff", "--track", "Drums", "--from-scene", "1", "--to-scene", "3")
            result = self.call(*args, "--bars", "2")
            self.assertEqual(result["matching"], 1)
            self.assertEqual([n["velocity"] for n in result["added"]], [90])
            self.assertEqual([n["velocity"] for n in result["removed"]], [100])
            self.assertEqual(len(self.call(*args)["removed"]), 2)
            self.assertEqual(server.writes, [])

    def test_clip_status_reads_live_flags_without_writes(self):
        with AbletonOSCDouble(self.listener) as server:
            result = self.call("clip", "status", "--track", "Audio", "--scene", "1")
            self.assertEqual(result, {"track": "Audio", "scene": 1, "is_playing": False, "is_triggered": True})
            self.call("clip", "status", "--track", "Audio", "--scene", "2", code="empty_slot")
            self.assertEqual(server.writes, [])

    def test_clip_playback_targets_only_the_requested_clip(self):
        with AbletonOSCDouble(self.listener) as server:
            for action in ("launch", "stop"):
                result = self.call("clip", action, "--track", "Audio", "--scene", "1")
                self.assertEqual(result["status"], "sent")
                self.call("clip", action, "--track", "Drums", "--scene", "2", code="empty_slot")
            self.assertEqual(server.writes, [("/live/clip/fire", (1, 0)), ("/live/clip/stop", (1, 0))])

    def test_dry_run_and_verified_round_trip(self):
        with AbletonOSCDouble(self.listener) as server:
            preview = self.create("--dry-run")
            self.assertEqual(preview["status"], "dry_run")
            self.assertEqual(preview["length_beats"], 8)
            self.assertEqual(server.writes, [])
            result = self.create()
            self.assertEqual(result["status"], "verified")
            self.assertEqual(result["note_count"], preview["note_count"])
            read = self.call("clip", "read", "--track", "Drums", "--scene", "2")
            self.assertEqual(result["clip"], read["clip"])
            self.create(code="occupied_slot")
            self.assertEqual(server.writes[0], (CREATE, (0, 1, 8.0)))
            self.assertEqual(server.writes[1][0], ADD)
            self.assertEqual(len(server.writes), 2)

    def test_occupancy_rechecked_after_dry_run(self):
        with AbletonOSCDouble(self.listener) as server:
            self.create("--dry-run")
            server.clips[0, 1] = (4.0, [])
            self.create(code="occupied_slot")
            self.assertEqual(server.writes, [])

    def test_unverified_creation_never_inserts_notes(self):
        for dropped_write, expected_state in ((True, "empty"), (False, "occupied")):
            with self.subTest(dropped_write=dropped_write), AbletonOSCDouble(self.listener) as server:
                if dropped_write:
                    server.next(CREATE, dropped)
                else:
                    server.next(OCCUPIED, dropped, offset=3)
                error = self.create(code="creation_unverified")["error"]
                self.assertEqual((error["track"], error["scene"], error["slot_state"]),
                                 ("Drums", 2, expected_state))
                self.assertEqual(server.writes, [(CREATE, (0, 1, 8.0))])

    def test_unverified_insertion_never_retries(self):
        with AbletonOSCDouble(self.listener) as server:
            server.next(NOTES, dropped, offset=3)
            error = self.create(code="insertion_unverified")["error"]
            self.assertEqual(error["slot_state"], "occupied")
            self.assertEqual(error["cause"], "timeout")
            self.assertEqual([address for address, _ in server.writes], [CREATE, ADD])

    def test_partial_write_is_reported(self):
        with AbletonOSCDouble(self.listener) as server:
            def corrupt_insertion(double, args):
                double.clips[args[:2]][1].pop()

            server.next(ADD, corrupt_insertion, after_apply=True)
            error = self.create(code="verification_failed")["error"]
            self.assertEqual(error["expected_note_count"] - error["observed_note_count"], 1)
            self.assertEqual([address for address, _ in server.writes], [CREATE, ADD])

    def test_invalid_files_are_rejected_before_contacting_live(self):
        invalid = [
            {"length_beats": 0}, {"length_beats": float("inf")}, {"pitch": 128}, {"pitch": True},
            {"start": float("nan")}, {"duration": 0}, {"duration": 9}, {"start": -0.1},
            {"velocity": 127.01}, {"mute": 1}, {"duration": 1e-80}, {"duration": 1e80},
        ]
        with tempfile.TemporaryDirectory() as directory:
            notes_path = Path(directory) / "notes.json"
            for change in invalid:
                with self.subTest(change=change):
                    note = {"pitch": 36, "start": 0, "duration": 0.5, "velocity": 100, "mute": False}
                    length = change.get("length_beats", 8)
                    note.update({key: value for key, value in change.items() if key != "length_beats"})
                    notes_path.write_text(json.dumps({"length_beats": length, "notes": [note]}))
                    self.create(code="invalid_notes", sample=notes_path)
        self.call("clip", "read", "--track", "Drums", code="usage")

    def test_comparison_preserves_duplicates_and_allows_osc_rounding(self):
        low = Note(36, 0.125, 0.25, 100, False)
        high = low._replace(start=0.1250015)
        between = low._replace(start=0.1250008)
        self.assertTrue(same_notes((between, low, low), (low, high, low)))
        self.assertFalse(same_notes((between, low, low), (low, high, high)))


if __name__ == "__main__":
    unittest.main()
