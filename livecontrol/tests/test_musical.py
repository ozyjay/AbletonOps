from collections import Counter
import json
import math
from pathlib import Path
import random
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave

from livecontrol import cli, osc, session
from livecontrol.backend import SlotRef, is_number
from livecontrol.backends.abletonosc import AbletonOSC
from livecontrol.notes import Clip, Note, load_clip, same_notes, transform
from memory_backend import MemoryBackend
from support import AbletonOSCDouble, CLIHarness


CASES = range(100)


def wire_float(value):
    return struct.unpack("!f", struct.pack("!f", value))[0]


def generated_clip(seed):
    rng = random.Random(seed)
    notes = [Note(rng.choice((0, 127, rng.randrange(128))), wire_float(rng.uniform(0, 3)),
                  wire_float(rng.uniform(0.01, 1)), wire_float(rng.uniform(0, 127)), rng.choice((True, False)))
             for _ in range(rng.randrange(9))]
    if notes:
        notes.extend(notes[:2])
    return Clip(8.0, tuple(notes))


def unroll_midi(path):
    data = memoryview(path.read_bytes())
    header, header_length, file_format, tracks, division = struct.unpack_from("!4sIHHH", data)
    assert (header, header_length, file_format, tracks) == (b"MThd", 6, 0, 1)
    track, size = struct.unpack_from("!4sI", data, 14)
    assert track == b"MTrk" and len(data) == 22 + size
    tick = 0
    values = iter(data[22:])

    def variable_length(byte):
        result = 0
        while True:
            result = result * 128 + byte % 128
            if byte < 128:
                return result
            byte = next(values)

    events = []
    for delta in values:
        tick += variable_length(delta)
        status = next(values)
        if status == 0xff:
            assert (next(values), variable_length(next(values))) == (0x2f, 0)
            assert next(values, None) is None
            return division, events, tick
        assert status in (0x80, 0x90)
        events.append((tick, "on" if status == 0x90 else "off", next(values), next(values)))
    raise ValueError("Missing end of track")


class MIDIProperties(unittest.TestCase):
    def test_permutations_and_duplicate_sensitive_diff_against_multiset(self):
        for seed in CASES:
            with self.subTest(seed=seed):
                original = generated_clip(seed)
                shuffled = list(original.notes)
                random.Random(seed).shuffle(shuffled)
                self.assertTrue(same_notes(original.notes, shuffled))
                if shuffled:
                    shuffled.pop()
                    shuffled.append(Note(1, 7.0, 0.25, 80.0, False))
                expected = Counter(original.notes)
                actual = Counter(shuffled)
                self.assertEqual(same_notes(original.notes, shuffled), expected == actual)

                class Slots(session.Session):
                    def _session_clip(self, track, scene):
                        return original if scene == 1 else Clip(8.0, tuple(shuffled))

                diff = Slots(None).diff("Drums", 1, 2, None)
                self.assertEqual(diff["matching"], sum(min(count, actual[note]) for note, count in expected.items()))
                self.assertEqual(Counter(tuple(n.values()) for n in diff["removed"]), expected - actual)
                self.assertEqual(Counter(tuple(n.values()) for n in diff["added"]), actual - expected)

    def test_selected_transforms_preserve_unselected_notes_and_inputs(self):
        for seed in CASES:
            with self.subTest(seed=seed):
                rng = random.Random(seed)
                start = rng.randrange(4, 9) / 4
                selected = Note(rng.randrange(1, 127), start, rng.randrange(2, 5) / 4, rng.randrange(128), True)
                outside = (selected._replace(start=0.5), selected._replace(start=3.0))
                clip = Clip(8.0, (outside[0], selected, selected, outside[1]))
                original_payload = clip.musical_payload()
                options = {"start": 1.0, "end": 3.0}
                checks = (
                    ("transpose", 1.0, {}, selected._replace(pitch=selected.pitch + 1)),
                    ("shift", 0.5, {}, selected._replace(start=start + 0.5)),
                    ("trim", 0.25, {}, selected._replace(duration=0.25)),
                    ("stretch", 1.5, {}, selected._replace(start=1 + (start - 1) * 1.5, duration=selected.duration * 1.5)),
                    ("velocity", 48.0 if seed % 2 else -48.0, {},
                     selected._replace(velocity=max(0, min(127, selected.velocity + (48 if seed % 2 else -48))))),
                    ("quantize", 1.0, {"grid": 0.5}, selected._replace(start=(int(start * 4) + 1) // 2 / 2)),
                )
                for operation, amount, extra, expected in checks:
                    result = transform(clip, operation, amount, **options, **extra)["clip"]
                    edited = Clip(result["length_beats"], tuple(Note(**note) for note in result["notes"]))
                    self.assertEqual(edited.notes, (outside[0], expected, expected, outside[1]), operation)
                    if operation in ("transpose", "shift"):
                        # The inverse selects the moved notes using their exact onset range.
                        inverse = transform(edited, operation, -amount, start=expected.start, end=expected.start + 0.125)
                        self.assertEqual(inverse["clip"], original_payload, operation)
                result = transform(clip, "humanize", 0.125, seed=seed, **options)
                self.assertEqual(result, transform(clip, "humanize", 0.125, seed=seed, **options))
                self.assertEqual(result["clip"]["notes"][::3], original_payload["notes"][::3])
                for edited in result["clip"]["notes"][1:3]:
                    self.assertLessEqual(abs(edited["start"] - start), 0.125)
                self.assertEqual(clip.musical_payload(), original_payload)

    def test_invalid_generated_payloads_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "generated.json"
            for seed in CASES:
                with self.subTest(seed=seed):
                    valid = {"pitch": 60, "start": 1, "duration": 0.25, "velocity": 100, "mute": False}
                    mutations = ({"pitch": 128 + seed}, {"pitch": -1 - seed}, {"duration": 2.0 ** (-150 - seed)},
                                 {"velocity": math.inf}, {"start": math.nan}, {"start": -0.125}, {"mute": "false"})
                    path.write_text(json.dumps({"length_beats": 8, "notes": [valid | mutations[seed % len(mutations)]]}),
                                    encoding="utf-8")
                    with self.assertRaises(osc.LiveControlError) as error:
                        load_clip(path)
                    self.assertEqual(error.exception.code, "invalid_notes")


class MusicalCLI(CLIHarness):
    def test_note_diagnostics_preserve_cli_and_stop_before_backend(self):
        backend = Mock()
        parser = cli.parser()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "variation.json"
            note = {"pitch": 36, "start_beats": 0, "duration_beats": 0.5}
            clip = {"length_beats": 4, "notes": [note]}
            inline = json.dumps(clip | {"notes": [note] * 64})
            for arg, data, expected in [
                (inline, None, ("Inline JSON", "--notes variation.json")),
                (str(path), None, ("Cannot read note file", "variation.json")),
                (str(path), clip | {"tempo_bpm": 126}, ("unexpected", "tempo_bpm")),
                (str(path), clip, ("Note 1", "missing", "start", "duration", "velocity", "mute",
                                   "unexpected", "start_beats", "duration_beats")),
                (str(path), {"notes": [], "X" * 2000: 1}, ("missing length_beats", "unexpected")),
            ]:
                with self.subTest(expected=expected):
                    if data:
                        path.write_text(json.dumps(data))
                    args = parser.parse_args([*self.create_args, "--notes", arg, "--dry-run", "--json"])
                    with self.assertRaises(osc.LiveControlError):
                        cli.run(args, backend_factory=backend)
                    backend.assert_not_called()
                    message = self.create("--dry-run", sample=arg, code="invalid_notes")["error"]["message"]
                    for phrase in expected:
                        self.assertIn(phrase, message)
                    self.assertLess(len(message), 420)
            valid = Clip(4, (Note(36, 0, .5, 90, False),))
            path.write_text(json.dumps(valid.musical_payload()), encoding="utf-8-sig")
            self.assertEqual(load_clip(path), valid)

    def test_invalid_note_structure_and_wire_overflow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            for bad in ('{"notes":[]}', '{"length_beats":1,"notes":{},"notes":[]}',
                        '{"length_beats":1,"notes":{}}', '{"length_beats":1,"notes":[{}]}'):
                path.write_text(bad)
                self.call("transform", "shift", "--notes", path, "--amount", 0, code="invalid_notes")
            path.write_text(json.dumps(Clip(4, (Note(60, 1, 1, 90, False),)).musical_payload()))
            self.call("transform", "stretch", "--notes", path, "--amount", "1e80", code="transform_out_of_range")
            self.call("transform", "quantize", "--notes", path, "--amount", 1, "--grid", "1e-320", code="usage")
            self.call("transform", "shift", "--notes", path, "--amount", "inf", code="usage")
            self.call("delivery", "export-midi", "--notes", path, "--output", path, code="usage")

    def test_release_at_float32_boundary_and_bad_rate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            note = Note(60, 0.2, 0.8, 90, False)
            path.write_text(json.dumps(Clip(1, (note,)).musical_payload()))
            preview = self.call("transform", "velocity", "--notes", path, "--amount", 1)
            path.write_text(json.dumps(preview["clip"]))
            exported = self.call("delivery", "export-midi", "--notes", path, "--output", path.with_suffix(".mid"))
            self.assertEqual(exported["duration_ticks"], 960)
            for duration in (0.801, 0.800000001):
                path.write_text(json.dumps(Clip(1, (note._replace(duration=duration),)).musical_payload()))
                self.call("transform", "velocity", "--notes", path, "--amount", 1, code="invalid_notes")
            wav = path.with_suffix(".wav")
            with wave.open(str(wav), "wb") as writer:
                writer.setparams((2, 3, 48000, 0, "NONE", "none"))
                writer.writeframes(bytes(6))
            with wav.open("r+b") as stream:
                stream.seek(24)
                stream.write(bytes(4))
            self.call("delivery", "inspect-stems", wav, code="invalid_stem")

    def test_timing_and_downbeat_selection(self):
        timing = ("timing", "--bars", 16, "--section-bars", 4, "--bpm", 120, "--meter")
        result = self.call(*timing, "4/4")
        self.assertEqual(result["section_starts"] + [result["end_beat"]], [0, 16, 32, 48, 64])
        self.assertEqual(result["offbeats_in_bar"], [0.5, 1.5, 2.5, 3.5])
        self.assertEqual(result["duration_seconds"], 32)
        self.assertEqual(self.call(*timing, "6/8", "--subdivision", 16)["end_beat"], 48)
        for args in [("4",), ("4/3",), ("4/4", "--bars", 0), ("6/8", "--subdivision", 7),
                     ("3/4", "--bpm", "nan")]:
            self.call(*timing, *args, code="usage")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bass.json"
            clip = Clip(8, tuple(Note(36, start, 0.5, 94, False) for start in (0, 1, 2, 4)))
            path.write_text(json.dumps(clip.musical_payload()))
            flags = ("--notes", path, "--amount", 0.25, "--bar-starts", "4/4")
            shifted = self.call("transform", "shift", *flags)
            self.assertEqual([c["note"] for c in shifted["changes"]], [1, 4])
            expected = [n._replace(start=s)._asdict() for n, s in zip(clip.notes, (0.25, 1, 2, 4.25))]
            self.assertEqual(shifted["clip"]["notes"], expected)
            self.assertEqual(load_clip(path), clip)
            self.call("transform", "trim", *flags, code="usage")

    def test_generated_create_read_round_trips_at_wire_precision(self):
        with tempfile.TemporaryDirectory() as folder, AbletonOSCDouble(self.listener) as server:
            server.scenes = tuple(f"Generated {seed}" for seed in CASES)
            server.clips.clear()
            path = Path(folder) / "round-trip.json"
            with patch.multiple(osc, COMMAND_PORT=self.listener.getsockname()[1], REPLY_PORT=0), \
                    AbletonOSC.connect(0.25) as backend:
                client = session.Session(backend)
                for seed in CASES:
                    with self.subTest(seed=seed):
                        original = generated_clip(seed)
                        if seed == 0:
                            original = Clip(8.0, (Note(0, 0.0, 2.0 ** -149, 0.0, False),
                                                  Note(127, 7.999999523162842, 2.0 ** -21, 127.0, True)))
                        wanted = original.musical_payload()
                        path.write_text(json.dumps(wanted), encoding="utf-8")
                        loaded = load_clip(path)
                        self.assertEqual(loaded, original)
                        self.assertEqual(client.create("Drums", seed + 1, loaded, False)["status"], "verified")
                        observed = client.read("Drums", seed + 1)["clip"]
                        self.assertEqual(observed["length_beats"], wanted["length_beats"])
                        self.assertCountEqual(observed["notes"], wanted["notes"])

    def test_all_transform_operations_have_positive_and_negative_cli_cases(self):
        note = Note(60, 1.25, 0.5, 90.0, False)
        with tempfile.TemporaryDirectory() as folder, AbletonOSCDouble(self.listener) as server:
            path = Path(folder) / "clip.json"
            path.write_text(json.dumps(Clip(4, (note,)).musical_payload()), encoding="utf-8")
            for operation, amount, options, invalid, bad_options, code in (
                ("transpose", 1, (), 69, (), "transform_out_of_range"),
                ("shift", -1, (), -2, (), "transform_out_of_range"),
                ("trim", 0.25, (), 0, (), "usage"),
                ("stretch", 1.5, (), 4, (), "transform_out_of_range"),
                ("quantize", 1, ("--grid", 0.5), 1, ("--grid", 0), "usage"),
                ("velocity", 38, (), 0.25, (), "usage"),
                ("humanize", 0.25, ("--seed", 42), 0.25, (), "usage"),
            ):
                with self.subTest(operation=operation):
                    base = ("transform", operation, "--notes", path, "--amount")
                    result = self.call(*base, amount, *options)
                    self.assertEqual(result["operation"], operation)
                    self.assertEqual(result["status"], "preview")
                    self.assertEqual(len(result["changes"]), 1)
                    self.call(*base, invalid, *bad_options, code=code)
            self.assertEqual(server.packets, [])

    def test_diff_excludes_pickups_and_exact_two_bar_boundary_in_three_meters(self):
        for numerator, denominator, boundary in ((4, 4, 8.0), (6, 8, 6.0), (7, 8, 7.0)):
            with self.subTest(meter=(numerator, denominator)), AbletonOSCDouble(self.listener) as server:
                server.song.update(signature_numerator=numerator, signature_denominator=denominator)
                before = wire_float(boundary - 2.0 ** -21)
                keep = (60, before, 0.5, 90, False)
                server.clips[0, 0] = (12.0, [(60, -0.125, 0.5, 90, False), keep, keep, (70, boundary, 0.5, 90, False)])
                server.clips[0, 1] = (12.0, [keep, (72, boundary, 0.5, 90, False)])
                args = ("clip", "diff", "--track", "Drums", "--from-scene", 1, "--to-scene", 2, "--bars")
                diff = self.call(*args, 2)
                self.assertEqual(diff["matching"], 1)
                self.assertEqual(diff["added"], [])
                self.assertEqual([tuple(note.values()) for note in diff["removed"]], [keep])
                self.call(*args, 0, code="usage")
                self.assertEqual(server.writes, [])

    def test_clip_diagnose_find_and_selection_report_onset_and_release(self):
        with AbletonOSCDouble(self.listener) as server:
            server.clips[0, 0] = (8.0, [(60, -0.5, 1.0, 63, False), (62, 3.5, 1.0, 80, True), (62, 4, 1, 90, True)])
            server.clips[0, 1] = (8.0, [])
            server.clips[0, 2] = (8.0, [])
            server.clip_state((0, 0))
            server.regions[0, 0]["loop_end"] = 4.0
            args = ("--track", "Drums", "--scene", 1)
            result = self.call("clip", "diagnose", *args)
            self.assertEqual([result[key] for key in ("first_note_beat", "last_release_beat", "notes_starting_before_region",
                                                      "notes_starting_at_or_after_region", "notes_releasing_after_region")],
                             [-0.5, 5.0, 1, 1, 2])
            self.call("clip", "diagnose", "--track", "Audio", "--scene", 1, code="audio_clip")
            selection = ("clip", "select", *args, "--from-beat", 3.5, "--before-beat")
            self.assertEqual([note["start"] for note in self.call(*selection, 4, "--muted")["notes"]], [3.5])
            self.call(*selection, 3.5, code="usage")
            self.call("clip", "find-empty", "--track", "Drums", code="no_empty_slot")
            self.assertEqual(self.call("clip", "find-empty", "--track", "Audio")["scene"], 2)
            self.assertEqual(server.writes, [])

    def test_clip_settings_and_all_audio_properties(self):
        with AbletonOSCDouble(self.listener) as server:
            server.clip_values[(server.names.index("Audio"), 0)] = {"pitch_fine": 0.0}
            for command, track, fields in (
                ("settings", "Drums", (("launch_mode", 3, 4), ("launch_quantization", 5, 15), ("legato", True, 2))),
                ("audio-set", "Audio", (("gain", 0.25, -1), ("pitch_coarse", -48, -49),
                                         ("pitch_fine", 12.5, 50.5), ("warping", True, 2))),
            ):
                args = ("--track", track, "--scene", 1)
                read = ("clip", "audio" if command == "audio-set" else command, *args)
                count = len(server.writes)
                result = self.call(*read)
                if command == "audio-set":
                    self.assertEqual(result["properties"]["file_path"], "sample.wav")
                    self.assertEqual(result["properties"]["sample_length"], 48000)
                self.assertEqual(len(server.writes), count)
                index = server.names.index(track)
                sentinel = server.clip_state((1 - index, 0))
                for field, value, invalid in fields:
                    setter = ("clip", command, *args, "--property", field, "--value")
                    self.repeat(server, *setter, json.dumps(value), invalid=(*setter, json.dumps(invalid)))
                    self.assertEqual(self.call(*read)["properties"][field], value)
                self.assertEqual(server.clip_state((1 - index, 0)), sentinel)
                self.assertEqual(server.writes[count:], [(f"/live/clip/set/{field}", (index, 0, value))
                                                         for field, value, _ in fields])
            for command in "audio", "audio-set":
                self.call("clip", command, "--track", "Drums", "--scene", 1, code="midi_clip")

    def test_export_events_with_independent_midi_reader_and_validate_pcm(self):
        with tempfile.TemporaryDirectory() as folder, AbletonOSCDouble(self.listener) as server:
            path = Path(folder) / "clip.json"
            path.write_text(json.dumps(Clip(2.0, (Note(60, 0.0, 0.25, 90, False), Note(60, 0.25, 0.25, 75, False),
                                                  Note(61, 0.125, 0.5, 80, False), Note(64, 0.0, 0.5, 88, True))).musical_payload()),
                            encoding="utf-8")
            output = Path(folder) / "clip.mid"
            args = ("delivery", "export-midi", "--notes", path, "--output", output)
            self.assertEqual(self.call(*args)["muted_notes_omitted"], 1)
            division, events, length = unroll_midi(output)
            self.assertEqual((division, length), (960, 1920))
            self.assertEqual(events, [(0, "on", 60, 90), (120, "on", 61, 80), (240, "off", 60, 0),
                                      (240, "on", 60, 75), (480, "off", 60, 0), (600, "off", 61, 0)])
            original = output.read_bytes()
            self.call(*args, code="io_error")
            self.assertEqual(output.read_bytes(), original)
            overlapping = Clip(2.0, (Note(60, 0.0, 0.5, 90.0, False), Note(60, 0.25, 0.5, 90.0, False)))
            path.write_text(json.dumps(overlapping.musical_payload()), encoding="utf-8")
            unused_output = output.with_name("overlap.mid")
            self.call(*args[:-1], unused_output, code="midi_overlap")
            self.assertFalse(unused_output.exists())
            valid = Path(folder) / "valid.wav"
            with wave.open(str(valid), "wb") as file:
                file.setparams((2, 2, 48000, 480, "NONE", "not compressed"))
                file.writeframes(bytes(480 * 4))
            args = ("delivery", "inspect-stems")
            broken = Path(folder) / "truncated.wav"
            broken.write_bytes(valid.read_bytes()[:-4])
            self.assertEqual(self.call(*args, valid, "--frames", 480)["stems"][0]["frames"], 480)
            self.call(*args, valid, "--sample-rate", 44100, code="stem_mismatch")
            self.call(*args, broken, code="invalid_stem")
            self.assertEqual(server.packets, [])

    def test_audition_cli_queues_once_and_waits_for_target_playback(self):
        fire = "/live/clip/fire"
        playing = "/live/clip/get/is_playing"
        for numerator, denominator, clip_grid, early, eligible in (
            (4, 4, 0, 16.75, 16.875), (6, 8, 5, 15.5, 15.625), (7, 8, 0, 16.125, 16.25),
        ):
            with self.subTest(meter=(numerator, denominator), clip_grid=clip_grid), AbletonOSCDouble(self.listener) as server:
                server.clips[0, 1] = (8.0, [])
                server.song.update(signature_numerator=numerator, signature_denominator=denominator)
                server.clip_values = {(0, scene): {"launch_quantization": clip_grid} for scene in (0, 1)}
                for occurrence, flag in enumerate((True, True, True, False, True), 1):
                    server.script(playing, occurrence, lambda double, args, value=flag: (*args, value))
                server.next("/live/clip/get/is_triggered", lambda double, args: (*args, False))
                for occurrence, beat in enumerate((12.0, early, eligible), 1):
                    server.script("/live/song/get/current_song_time", occurrence, lambda double, args, value=beat: (value,))
                args = ("clip", "audition", "--track", "Drums", "--from-scene", 1, "--to-scene", 2, "--bars", 2)
                self.assertEqual(self.call(*args)["status"], "playing")
                self.assertEqual(server.writes, [(fire, (0, 0)), (fire, (0, 1))])
                queued = server.packets.index((fire, (0, 1)))
                self.assertEqual(server.packets[:queued].count(("/live/song/get/current_song_time", ())), 3)
                self.assertEqual(server.packets[-2:], [(playing, (0, 1))] * 2)
                server.clip_values[0, 1]["launch_quantization"] = 2
                self.call(*args, code="quantization")
                self.assertEqual(len(server.writes), 2)

    def test_audition_clock_rejects_stall_jump_missed_window_and_interruption(self):
        class Clock:
            elapsed = 0.0

            def monotonic(self):
                return self.elapsed

            def sleep(self, seconds):
                self.elapsed += seconds

        class Playback(MemoryBackend):
            def __init__(self, beats, interrupt):
                super().__init__()
                self.positions = iter(beats)
                self.last = beats[0]
                self.interrupt = interrupt
                self.song.update(tempo=120, signature_numerator=6, signature_denominator=8)
                for slot in (SlotRef(0, 0), SlotRef(0, 1)):
                    self.seed_clip(slot, Clip(8, ()))

            def song_property(self, field, valid=is_number):
                if field == "current_song_time":
                    self.last = next(self.positions, self.last)
                    self.song["tempo"] = 90  # The queue decision uses song position after launch.
                    return self.last
                return super().song_property(field, valid)

            def clip_property(self, slot, field, valid=is_number):
                if field == "is_playing":
                    return slot == SlotRef(0, 0) and (self.last == 12 or not self.interrupt)
                return super().clip_property(slot, field, valid)

        for positions, interrupt, code, queue in (((12, 12), False, "timeout", False), ((12, 11), False, "timing", False),
                                                   ((12, 18), False, "timing", False), ((12, 13), True, "interrupted", False),
                                                   ((12, 15.59, 15.6, 18), False, "timeout", True)):
            with self.subTest(positions=positions, interrupt=interrupt):
                clock, backend = Clock(), Playback(positions, interrupt)
                with patch.object(session, "time", SimpleNamespace(monotonic=clock.monotonic, sleep=clock.sleep)):
                    with self.assertRaises(osc.LiveControlError) as error:
                        session.Session(backend).audition("Drums", 1, 2, 2)
                self.assertEqual(error.exception.code, code)
                expected = [("launch_clip", (SlotRef(0, 0),))]
                if queue:
                    expected.append(("launch_clip", (SlotRef(0, 1),)))
                self.assertEqual(backend.writes, expected)
                self.assertLess(clock.elapsed, 8)
