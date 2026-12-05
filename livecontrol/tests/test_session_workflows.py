import json
from pathlib import Path
import tempfile

from support import ADD, CREATE, NOTES, AbletonOSCDouble, CLIHarness, dropped


TRACK = ("--track", "LC Drums")
SOURCE = (*TRACK, "--scene", 1)
TARGET = (*TRACK, "--scene", 2)


class SessionWorkflows(CLIHarness):
    def setUp(self):
        super().setUp()
        self.trace = []

    def call(self, *args, **kwargs):
        result = super().call(*args, **kwargs)
        command = " ".join(map(str, args[:1 if args[0] in ("doctor", "inspect") else 2]))
        if "--dry-run" in args:
            command += " preview"
        self.trace.append(command)
        return result

    def fixture(self, server):
        server.names = ("LC Drums", "LC Audio")
        server.scenes = ("LC Source", "LC Target", "LC Neighbor")
        server.clips[0, 0] = (8.0, [(36, 0, 2, 96, False), (42, 1, 0.25, 78, False),
                                     (46, 1.125, 0.25, 74, False), (42, 7.75, 0.25, 70, True)])
        server.clips[0, 2] = (8.0, [(60, 2, 0.5, 67, False)])

    def inventory(self):
        self.call("doctor")
        return self.call("inspect")

    def variation_preview(self, path):
        self.inventory()
        source = self.call("clip", "read", *SOURCE)["clip"]
        self.assertEqual(self.call("clip", "find-empty", *TRACK)["scene"], 2)
        for note in source["notes"]:
            if note["pitch"] == 42:
                note["velocity"] -= 5
        path.write_text(json.dumps(source), encoding="utf-8")
        create = ("clip", "create", *TARGET, "--notes", path)
        self.assertEqual(self.call(*create, "--dry-run")["status"], "dry_run")
        return source, create

    def test_variation_previews_applies_once_and_reports_musical_diff(self):
        with tempfile.TemporaryDirectory() as folder, AbletonOSCDouble(self.listener) as server:
            self.fixture(server)
            source, sentinel = server.clip_state((0, 0)), server.clip_state((0, 2))
            wanted, create = self.variation_preview(Path(folder) / "variation.json")
            self.assertEqual(server.writes, [])
            self.call(*create)
            observed = self.call("clip", "read", *TARGET)
            self.assertEqual(observed["clip"]["length_beats"], wanted["length_beats"])
            self.assertCountEqual(observed["clip"]["notes"], wanted["notes"])
            diff = self.call("clip", "diff", *TRACK, "--from-scene", 1, "--to-scene", 2)
            changes = [(before["pitch"], after["velocity"] - before["velocity"])
                       for before, after in zip(diff["removed"], diff["added"])]
            report = {"track": observed["track"], "scene": observed["scene"], "length": observed["clip"]["length_beats"],
                      "unchanged_notes": diff["matching"], "pitch_and_velocity_delta": changes}
            self.assertEqual(report, {"track": "LC Drums", "scene": 2, "length": 8.0, "unchanged_notes": 2,
                                      "pitch_and_velocity_delta": [(42, -5), (42, -5)]})
            self.assertEqual(self.trace, ["doctor", "inspect", "clip read", "clip find-empty", "clip create preview",
                                          "clip create", "clip read", "clip diff"])
            self.assertEqual([address for address, _ in server.writes], [CREATE, ADD])
            self.assertEqual(server.clip_state((0, 0)), source)
            self.assertEqual(server.clip_state((0, 2)), sentinel)

    def test_phrase_preview_and_ambiguous_identity_leave_set_untouched(self):
        for ambiguous in (False, True):
            with self.subTest(ambiguous=ambiguous), AbletonOSCDouble(self.listener) as server:
                self.trace.clear()
                self.fixture(server)
                if ambiguous:
                    server.names = ("LC Drums", "LC Drums")
                source = server.clip_state((0, 0))
                inventory = self.inventory()
                names = [track["name"] for track in inventory["tracks"]]
                if names.count("LC Drums") == 1:
                    diagnostic = self.call("clip", "diagnose", *SOURCE)
                    preview = self.call("clip", "playback-region", *SOURCE, "--start", diagnostic["first_note_beat"],
                                        "--end", diagnostic["last_release_beat"], "--no-looping", "--dry-run")
                    self.assertEqual(preview["after"]["end_marker"], 8.0)
                    report = {"track": preview["track"], "scene": preview["scene"], "status": preview["status"]}
                else:
                    report = {"status": "blocked", "reason": "Multiple tracks named LC Drums"}
                if ambiguous:
                    self.assertEqual(report, {"status": "blocked", "reason": "Multiple tracks named LC Drums"})
                    self.assertEqual(self.trace, ["doctor", "inspect"])
                else:
                    self.assertEqual(report, {"track": "LC Drums", "scene": 1, "status": "dry_run"})
                    self.assertEqual(self.trace, ["doctor", "inspect", "clip diagnose", "clip playback-region preview"])
                self.assertEqual(server.writes, [])
                self.assertEqual(server.clip_state((0, 0)), source)

    def test_create_timeout_observes_occupied_empty_clip_without_retry_or_cleanup(self):
        with tempfile.TemporaryDirectory() as folder, AbletonOSCDouble(self.listener) as server:
            self.fixture(server)
            source, sentinel = server.clip_state((0, 0)), server.clip_state((0, 2))
            _, create = self.variation_preview(Path(folder) / "variation.json")
            server.next(NOTES, dropped)
            error = self.call(*create, code="creation_unverified")["error"]
            inspection = self.call("inspect")
            occupied = inspection["tracks"][0]["slots"][1]["has_clip"]
            observed = self.call("clip", "read", *TARGET)["clip"]
            report = {"track": error["track"], "scene": error["scene"], "occupied": occupied,
                      "length": observed["length_beats"], "notes": len(observed["notes"]), "outcome": error["code"]}
            self.assertEqual(report, {"track": "LC Drums", "scene": 2, "occupied": True, "length": 8.0,
                                      "notes": 0, "outcome": "creation_unverified"})
            self.assertEqual(self.trace, ["doctor", "inspect", "clip read", "clip find-empty", "clip create preview",
                                          "clip create", "inspect", "clip read"])
            self.assertEqual(server.writes, [(CREATE, (0, 1, 8.0))])
            self.assertEqual(server.clip_state((0, 0)), source)
            self.assertEqual(server.clip_state((0, 2)), sentinel)

    def test_variation_stops_if_another_editor_fills_previewed_slot(self):
        with tempfile.TemporaryDirectory() as folder, AbletonOSCDouble(self.listener) as server:
            self.fixture(server)
            source = server.clip_state((0, 0))
            _, create = self.variation_preview(Path(folder) / "variation.json")
            server.clips[0, 1] = (8.0, [(72, 2.0, 0.5, 65, False)])
            occupied = server.clip_state((0, 1))
            result = self.call(*create, code="occupied_slot")
            self.assertIn("already contains a clip", result["error"]["message"])
            self.assertEqual(self.trace, ["doctor", "inspect", "clip read", "clip find-empty", "clip create preview", "clip create"])
            self.assertEqual(server.writes, [])
            self.assertEqual(server.clip_state((0, 0)), source)
            self.assertEqual(server.clip_state((0, 1)), occupied)
