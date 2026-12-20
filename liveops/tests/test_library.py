from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from liveops.cli import main
from liveops.browser_index import finish_refresh, open_browser_index, start_refresh
from liveops.browser_library import RefreshOutcome, refresh_browser
from liveops.library import load_config
from liveops.library_index import finish_scan, open_index, stage_assets, start_scan
from liveops.library_scan import ScanReport, scan_assets


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.parent = Path(temp).resolve()
        self.config = self.parent / "library #1.toml"
        self.root = self.parent / "User Library"
        self.root.mkdir()
        self.configure(user=(self.root.name, "user_library"))

    def configure(self, **roots):
        self.config.write_text("\n".join(
            f"[roots.{name}]\npath = {json.dumps(str(path), ensure_ascii=False)}\nsource = {json.dumps(source)}\n"
            for name, (path, source) in roots.items()
        ), encoding="utf-8")

    def file(self, relative, root=None):
        path = (self.root if root is None else root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"opaque fixture")
        return path

    def cli(self, action, *args, config=None):
        stdout, stderr = StringIO(), StringIO()
        offline_actions = {"setup", "refresh", "search", "plan-load", "browser-search", "browser-annotate"}
        config_args = ["--config", str(config or self.config)] if action in offline_actions else []
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(["library", action, *config_args, "--json", *args])
        return status, json.loads(stdout.getvalue())

    def test_setup_creates_and_refreshes_default_config_from_live_preferences(self):
        preferences = self.parent / "roaming/Ableton/Live 12/Preferences/Library.cfg"
        preferences.parent.mkdir(parents=True)
        preferences.write_text(
            '<Library><UserLibrary><LibraryProject>'
            f'<ProjectPath Value="{self.parent.as_posix()}"/><ProjectName Value="User Library"/>'
            '</LibraryProject></UserLibrary></Library>', encoding="utf-8",
        )
        self.file("My Rack.adg")
        app_data = self.parent / "local"
        default_config = app_data / "AbletonOps/LiveOps/library.toml"
        with patch.dict(os.environ, {"LOCALAPPDATA": str(app_data), "APPDATA": str(self.parent / "roaming")}):
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main(["library", "setup", "--json"]), 0)
            result = json.loads(stdout.getvalue())
        self.assertEqual(result["added_roots"], ["user"])
        self.assertEqual(Path(result["config"]), default_config)
        self.assertEqual(self.cli("search", "My Rack", config=default_config)[1]["matches"][0]["type"], "rack")

    def test_setup_previews_and_adds_roots_without_rewriting_existing_entries(self):
        packs = self.parent / "Factory Packs"
        packs.mkdir()
        self.file("Kit-909 Classic.adg", root=packs)
        self.config.write_bytes(self.config.read_bytes() + b"# Keep relative paths and comments\n")
        original = self.config.read_bytes()
        options = ("--factory-packs", str(packs))
        status, preview = self.cli("setup", *options, "--dry-run")
        self.assertEqual((status, preview["status"], preview["added_roots"]), (0, "preview", ["factory_packs"]))
        self.assertEqual(self.config.read_bytes(), original)
        self.assertFalse(self.config.with_suffix(".sqlite3").exists())

        self.assertEqual(self.cli("setup", *options)[0], 0)
        updated = self.config.read_bytes()
        self.assertTrue(updated.startswith(original))
        self.assertEqual(self.cli("setup", *options)[1]["added_roots"], [])
        self.assertEqual(self.cli("setup", "--factory-packs", str(self.root))[0], 2)
        self.assertEqual(self.config.read_bytes(), updated)
        self.assertEqual(self.cli("search", "Kit-909 Classic")[1]["matches"][0]["root"], "factory_packs")

    def test_setup_preserves_config_when_refresh_is_partial_and_can_retry(self):
        self.file("rack.adg")
        self.configure(user=(self.root.name, "user_library"), projects=("missing", "projects"))
        packs = self.parent / "Packs"
        packs.mkdir()
        status, result = self.cli("setup", "--factory-packs", str(packs))
        self.assertEqual((status, result["status"], result["added_roots"]), (1, "partial", ["factory_packs"]))
        (self.parent / "missing").mkdir()
        status, result = self.cli("setup")
        self.assertEqual((status, result["status"], result["added_roots"]), (0, "complete", []))

    def test_browser_catalogue_migrates_existing_index_and_retains_last_complete_refresh(self):
        self.file("Analog.adv")
        self.assertEqual(self.cli("refresh")[0], 0)
        disk = self.cli("search", "analog")[1]
        config = load_config(self.config)

        class Bridge:
            status = "complete"
            second = True
            altered = False

            def browser_page(self, *, scope=None, limit=None, cursor=None, generation=None):
                page = {"protocol": 2, "scope": "instruments", "observation": "host", "generation": "one",
                        "coverage": "partial", "reason": "more_pages", "cursor": "next", "offset": 0}
                item = {"id": "a", "name": "Analog", "folder": False, "source_key": "a",
                        "has_exact_reference": True, "installation": "unknown", "loadability": "unknown"}
                if cursor and self.status == "interrupted":
                    raise KeyboardInterrupt
                if cursor:
                    return page | {"coverage": self.status, "reason": None, "cursor": None, "offset": 1,
                                   "items": [item | {"id": "b", "source_key": "b"}]}
                if generation and self.altered:
                    return page | {"observation": "other", "items": [item]}
                if not self.second:
                    return page | {"coverage": "complete", "reason": None, "cursor": None, "items": [item]}
                return page | {"items": [item]}

        bridge = Bridge()

        @contextmanager
        def connect(_):
            yield bridge

        refresh = lambda: refresh_browser(config, "local", "instruments", connect=connect)
        self.assertEqual(refresh()[0]["status"], "complete")
        self.assertEqual(self.cli("search", "analog")[1], disk)
        indexed = self.cli("browser-search", "analog")[1]["matches"]
        self.assertEqual([match["name"] for match in indexed], ["Analog", "Analog"])
        self.assertNotEqual(indexed[0]["id"], indexed[1]["id"])
        combined = self.cli("search", "analog", "--include-browser", "--limit", "1")[1]
        self.assertEqual(combined["matches"], disk["matches"])
        self.assertEqual(combined["browser"]["next_offset"], 1)
        for status, exit_code in (("partial", 1), ("interrupted", 130)):
            bridge.status = status
            self.assertEqual(refresh()[1], exit_code)
            retained = self.cli("browser-search", "--id", indexed[0]["id"])[1]["matches"]
            self.assertEqual([match["freshness"] for match in retained], ["stale"])
        bridge.status = "complete"
        bridge.altered = True
        self.assertEqual(refresh()[0]["status"], "partial")
        bridge.altered = False
        bridge.second = False
        self.assertEqual(refresh()[0]["status"], "complete")
        used = self.cli("browser-search", "analog")[1]["matches"]
        self.assertEqual(len(used), 1)
        self.assertIn(used[0]["id"], {match["id"] for match in indexed})

        evidence = self.parent / "evidence.json"
        annotation = {"suitability": ["House bass"], "favorite": True,
                      "provenance": {"author": "fixture reviewer", "date": "2026-12-20", "source": "review.md"},
                      "audition": {"variable": "release", "baseline": "short", "variant": "long",
                                   "result": "short preferred", "source": "audition.md"}}
        evidence.write_text(json.dumps(annotation), encoding="utf-8")
        candidate = used[0]["id"]
        self.assertEqual(self.cli("browser-annotate", "--id", candidate, "--evidence", str(evidence))[0], 0)
        self.assertEqual(refresh()[0]["status"], "complete")
        recommended = self.cli("browser-search", "--use", "house BASS", "--favorites")[1]["matches"]
        self.assertEqual([(match["id"], match["curation"]) for match in recommended], [(candidate, annotation)])
        self.assertEqual(recommended[0]["installation"], "unknown")

        with open_browser_index(config, writable=True) as earlier, open_browser_index(config, writable=True) as later:
            start_refresh(earlier, "local", "instruments", "earlier", "1")
            start_refresh(later, "local", "instruments", "later", "2")
            self.assertTrue(finish_refresh(later, "local", "instruments", "later", RefreshOutcome("unavailable"), "3"))
            self.assertFalse(finish_refresh(earlier, "local", "instruments", "earlier", RefreshOutcome("complete"), "4"))
        retained = self.cli("browser-search", "analog")[1]["matches"]
        self.assertEqual([match["id"] for match in retained], [used[0]["id"]])
        self.assertEqual(retained[0]["curation"], annotation)

    def test_cli_index_search_types_pagination_and_unchanged_source(self):
        files = [self.file("A/Kické_100%.WAV"), self.file("B/Kické_100%.WAV"),
                 self.file("Bass.adg"), self.file("Drum.adv"), self.file("LFO.amxd"), self.file("Beat.alc"),
                 self.file("Swing.agr"), self.file("Playing.als"), self.file("Templates/Genre/New.als"),
                 self.file("Nested/Templates/Set.als"), self.file("Wave.asd")]
        samples = self.parent / "Samples"
        files.append(self.file("Kické_100%.WAV", root=samples))
        templates = self.parent / "More Templates"
        files.append(self.file("Clean.als", root=templates))
        self.configure(user=(self.root.name, "user_library"), samples=(samples, "samples"),
                       templates=(templates, "templates"))
        before = {file: (file.read_bytes(), file.stat().st_mtime_ns) for file in files}

        fresh_search = self.cli("search")[1]
        self.assertEqual(fresh_search["matches"], [])
        self.assertTrue(all(root["freshness"] == "unindexed" for root in fresh_search["roots"]))
        self.assertFalse(load_config(self.config).index.exists())

        process = subprocess.run(
            [sys.executable, "-m", "liveops", "library", "refresh", "--config", str(self.config), "--json"],
            cwd=self.parent, capture_output=True, text=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(process.returncode, 0, process.stderr + process.stdout)
        self.assertEqual(len(process.stdout.splitlines()), 1)
        self.assertEqual(json.loads(process.stdout)["status"], "complete")

        status, first = self.cli("search", "KICKÉ_100%", "--type", "sample", "--limit", "2")
        self.assertEqual(status, 0)
        self.assertEqual(first["next_offset"], 2)
        self.assertEqual([(item["root"], item["relative_path"]) for item in first["matches"]],
                         [("samples", "Kické_100%.WAV"), ("user", "A/Kické_100%.WAV")])
        second = self.cli("search", "KICKÉ_100%", "--limit", "2", "--offset", "2")[1]
        self.assertIsNone(second["next_offset"])
        item, = second["matches"]
        self.assertEqual(item["relative_path"], "B/Kické_100%.WAV")
        self.assertEqual(item["path"], str(files[1]))
        self.assertEqual(item["name"], files[1].name)
        self.assertEqual(item["freshness"], "fresh")
        self.assertEqual(item["size_bytes"], len(before[files[1]][0]))
        self.assertTrue(item["last_seen_at"].endswith("Z"))
        self.assertTrue(item["modified_at"].endswith("Z"))

        all_matches = self.cli("search")[1]["matches"]
        self.assertEqual({item["relative_path"]: item["type"] for item in all_matches}, {
            "A/Kické_100%.WAV": "sample", "B/Kické_100%.WAV": "sample", "Kické_100%.WAV": "sample",
            "Bass.adg": "rack", "Drum.adv": "preset", "LFO.amxd": "max_for_live_device", "Beat.alc": "clip",
            "Swing.agr": "groove", "Playing.als": "set", "Templates/Genre/New.als": "template",
            "Nested/Templates/Set.als": "set", "Clean.als": "template",
        })
        self.assertEqual(self.cli("search", "genre\\new", "--root", "user")[1]["matches"][0]["type"], "template")
        self.assertEqual(len(self.cli("search", "no matches")[1]["roots"]), 3)
        self.assertEqual({file: (file.read_bytes(), file.stat().st_mtime_ns) for file in files}, before)

    def test_guided_load_preview_requires_current_exact_asset_and_compatible_placement(self):
        sample = self.file("A/Kick.wav")
        self.file("B/Kick.wav")
        self.file("Bass.adg")
        args = ("--root", "user", "--set-title", "Scratch", "--track", "Audio")

        def preview(path, *options):
            return self.cli("plan-load", *args, path, *options)

        self.assertEqual(preview("A/Kick.wav", "--scene", "1")[0], 1)
        self.assertEqual(self.cli("refresh")[0], 0)
        status, plan = preview("a\\kick.wav", "--scene", "1")
        self.assertEqual(status, 0)
        self.assertEqual(plan["asset"]["path"], str(sample))
        self.assertEqual(plan["destination"], {"set_title": "Scratch", "track": "Audio", "scene": 1,
                                                "placement": "empty_session_slot"})
        self.assertFalse(plan["host_verified"])
        self.assertEqual(preview("Bass.adg")[1]["destination"]["placement"], "append_device")
        for path, options in (("Kick.wav", ("--scene", "1")), ("../A/Kick.wav", ("--scene", "1")),
                              ("A/Kick.wav", ()), ("Bass.adg", ("--scene", "1"))):
            with self.subTest(path=path, options=options):
                self.assertEqual(preview(path, *options)[1]["error"]["code"], "load_plan_unavailable")
        sample.write_bytes(b"changed source content")
        self.assertIn("changed since indexing", preview("A/Kick.wav", "--scene", "1")[1]["error"]["message"])

    def test_load_preview_checks_supplied_live_destination(self):
        self.file("Kick.wav")
        self.assertEqual(self.cli("refresh")[0], 0)
        path = self.parent / "inspection.json"
        audio = {"name": "Audio", "has_midi_input": False, "slots": [{"scene": 2, "has_clip": False}]}
        midi = {"name": "MIDI", "has_midi_input": True, "slots": audio["slots"]}
        args = ("Kick.wav", "--root", "user", "--set-title", "Scratch", "--scene", "2",
                "--track", "Audio", "--inspection", str(path), "--observed-set-title")

        def preview(tracks, title="Scratch"):
            path.write_text(json.dumps({"tracks": tracks}), encoding="utf-8-sig")
            return self.cli("plan-load", *args, title)

        status, result = preview([midi, audio])
        self.assertEqual(status, 0)
        observation = result["target_observation"]
        self.assertEqual(observation["track_index"], 2)
        self.assertEqual(observation["track_order"], ["MIDI", "Audio"])
        self.assertEqual(observation["set_title"], "Scratch")
        self.assertEqual(observation["slot"], "empty")
        self.assertEqual(len(observation["inspection_sha256"]), 64)
        self.assertFalse(result["host_verified"])
        for tracks, title, reason in (
            ([audio], "Other", "Set title"), ([audio, audio], "Scratch", "ambiguous"),
            ([midi | {"name": "Audio"}], "Scratch", "MIDI track"),
            ([audio | {"slots": [{"scene": 2, "has_clip": True}]}], "Scratch", "occupied"),
            ([audio | {"slots": []}], "Scratch", "scene"),
            ([audio | {"slots": None}], "Scratch", "JSON inspection"),
        ):
            with self.subTest(reason=reason):
                status, result = preview(tracks, title)
                self.assertEqual(status, 1)
                self.assertIn(reason, result["error"]["message"])

    def test_verify_sample_load_requires_matching_readback_and_unchanged_neighbors(self):
        asset = self.file("Kick.wav")
        self.assertEqual(self.cli("refresh")[0], 0)

        def evidence(name, value):
            path = self.parent / f"{name}.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            return str(path)

        audio = {"name": "Audio", "has_midi_input": False, "slots": [{"scene": 2, "has_clip": False}]}
        neighbor = audio | {"name": "Neighbor"}
        before = {"tracks": [neighbor, audio], "tempo_bpm": 120, "scenes": [{"scene": 2, "name": ""}]}
        baseline = evidence("before", before)
        code, plan = self.cli("plan-load", "Kick.wav", "--root", "user", "--set-title", "Scratch",
                              "--track", "Audio", "--scene", "2", "--inspection", baseline,
                              "--observed-set-title", "Scratch")
        self.assertEqual(code, 0)
        preview = evidence("plan", plan)
        loaded = audio | {"name": "Kick", "slots": [{"scene": 2, "has_clip": True}]}
        after = before | {"tracks": [neighbor, loaded]}
        clip = {"track": 2, "scene": 2, "properties": {"file_path": str(asset)}}

        def verify(new_before, new_after, readback=None):
            clip_args = () if readback is None else ("--clip", evidence("clip", readback))
            return self.cli("verify-load", "--plan", preview, "--before", evidence("before", new_before),
                            "--after", evidence("after", new_after), "--observed-set-title", "Scratch", *clip_args)

        status, result = verify(before, before)
        self.assertEqual(status, 1)
        self.assertEqual(result["error"]["code"], "load_unverified")
        self.assertIn("outcome remains unknown", result["error"]["message"])
        status, result = verify(before, after)
        self.assertEqual(status, 1)
        self.assertEqual(result["error"]["code"], "load_unverified")
        self.assertIn("Supply clip audio read-back", result["error"]["message"])
        # The delayed post-dispatch observations establish the result without a dispatch receipt.
        status, result = verify(before, after, clip)
        self.assertEqual(status, 0)
        self.assertEqual((result["status"], result["track"], result["scene"]), ("verified", "Kick", 2))
        other_asset = self.file("Wrong.wav")
        for base, inventory, observed in (
            (before | {"tempo_bpm": 128}, after, clip),
            (before, after | {"tracks": [neighbor | {"name": "Changed"}, loaded]}, clip),
            (before, before, clip),
            (before, after, clip | {"track": 1}),
            (before, after, clip | {"properties": {"file_path": str(other_asset)}}),
        ):
            with self.subTest(base=base, inventory=inventory, observed=observed):
                status, result = verify(base, inventory, observed)
                self.assertEqual(status, 1)
                self.assertEqual(result["error"]["code"], "load_unverified")

    def test_verify_device_load_checks_exact_append_and_all_session_tracks(self):
        self.file("Bass.adg")
        self.assertEqual(self.cli("refresh")[0], 0)

        def evidence(name, value):
            path = self.parent / f"{name}.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            return str(path)

        inspection = evidence("inspection", {"tracks": [{"name": "Audio"}, {"name": "MIDI"}]})
        code, plan = self.cli("plan-load", "Bass.adg", "--root", "user", "--set-title", "Scratch",
                              "--track", "MIDI", "--inspection", inspection, "--observed-set-title", "Scratch")
        self.assertEqual(code, 0)
        preview = evidence("plan", plan)
        audio = {"track": "Audio", "track_index": 1, "devices": []}
        eq = {"device": 1, "name": "EQ"}
        bass_rack = {"device": 2, "name": "Bass Rack"}
        midi = {"track": "MIDI", "track_index": 2, "devices": [eq]}
        loaded = midi | {"devices": [eq, bass_rack]}
        before = ("--before-chain", evidence("audio-before", audio), "--before-chain", evidence("midi-before", midi))

        def verify(audio_after, midi_after):
            return self.cli("verify-device-load", "--plan", preview, "--before", inspection,
                            "--after", inspection, "--observed-set-title", "Scratch", "--device-name", "Bass Rack",
                            *before, "--after-chain", evidence("audio-after", audio_after),
                            "--after-chain", evidence("midi-after", midi_after))

        status, result = verify(audio, loaded)
        self.assertEqual(status, 0, result)
        self.assertEqual((result["verification"], result["track_index"], result["device"]),
                         ("device_name_and_order", 2, 2))
        for audio_after, midi_after, reason in (
            (audio, midi, "outcome remains unknown"),
            (audio | {"devices": [eq]}, loaded, "single expected append"),
            (audio, loaded | {"devices": [bass_rack, eq]}, "one-based chain order"),
            (audio, loaded | {"devices": [eq, bass_rack | {"name": "Other"}]}, "single expected append"),
            (audio, loaded | {"track_index": 1}, "distinct Session track"),
        ):
            with self.subTest(reason=reason):
                status, result = verify(audio_after, midi_after)
                self.assertEqual(status, 1)
                self.assertEqual(result["error"]["code"], "load_unverified")
                self.assertIn(reason, result["error"]["message"])

    def test_plan_native_device_binds_name_and_before_chains(self):
        def evidence(name, data):
            path = self.parent / f"{name}.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return str(path)

        track = {"name": "MIDI", "has_midi_input": True}
        midi = evidence("inspect", {"tracks": [track]})
        audio = evidence("inspect-audio", {"tracks": [track | {"has_midi_input": False}]})
        invert = {"device": 1, "name": "MPE Invert"}
        initial = {"track": "MIDI", "track_index": 1, "devices": [invert]}
        before = evidence("before-chain", initial)
        loaded = evidence("after-chain", initial | {"devices": [invert, {"device": 2, "name": "CC Control"}]})
        different = evidence("changed-baseline", initial | {"devices": [{"device": 1, "name": "Arpeggiator"}]})
        args = ("CC Control", "--category", "MIDI Effects", "--set-title", "Scratch",
                "--observed-set-title", "Scratch", "--track", "MIDI", "--before-chain", before)
        code, result = self.cli("plan-native-device", *args, "--inspection", audio)
        self.assertEqual(code, 1)
        self.assertIn("require a MIDI track", result["error"]["message"])
        code, plan = self.cli("plan-native-device", *args, "--inspection", midi)
        self.assertEqual(code, 0, plan)
        self.assertEqual(plan["before_chains"], [["MPE Invert"]])
        preview = evidence("preview", plan)
        verify = ("--plan", preview, "--before", midi, "--after", midi, "--after-chain", loaded,
                  "--observed-set-title", "Scratch", "--before-chain")
        code, result = self.cli("verify-device-load", *verify, before)
        self.assertEqual(code, 0, result)
        self.assertEqual((result["name"], result["device"]), ("CC Control", 2))
        code, result = self.cli("verify-device-load", *verify, different)
        self.assertEqual(code, 1)
        self.assertIn("differ from the native device preview", result["error"]["message"])
        code, result = self.cli("verify-device-load", *verify, before, "--device-name", "Different")
        self.assertEqual(code, 1)
        self.assertIn("differs from the native device preview", result["error"]["message"])

    def test_preset_readback_distinguishes_equal_device_names_with_different_values(self):
        self.file("Fix 64.adv")
        self.assertEqual(self.cli("refresh")[0], 0)

        def evidence(name, value):
            path = self.parent / f"{name}.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            return str(path)

        inspection = evidence("inspection", {"tracks": [{"name": "MIDI"}]})
        target = ("plan-load", "Fix 64.adv", "--root", "user", "--set-title", "Scratch",
                  "--track", "MIDI", "--inspection", inspection, "--observed-set-title", "Scratch")
        self.assertEqual(self.cli(*target, "--expect-parameter", "Out Hi=nan")[0], 2)
        code, plan = self.cli(*target, "--expect-parameter", "Out Hi=64")
        self.assertEqual(code, 0, plan)
        track = {"track": "MIDI", "track_index": 1}
        args = ("verify-device-load", "--plan", evidence("plan", plan), "--before", inspection,
                "--after", inspection, "--observed-set-title", "Scratch", "--device-name", "Velocity",
                "--before-chain", evidence("chain-before", track | {"devices": []}),
                "--after-chain", evidence("chain-after", track | {"devices": [{"device": 1, "name": "Velocity"}]}))
        self.assertEqual(self.cli(*args)[0], 1)
        parameters = track | {"device": 1, "parameters": [{"name": "Out Hi", "value": 96.0}]}
        self.assertIn("does not match", self.cli(*args, "--parameters", evidence("wrong", parameters))
                      [1]["error"]["message"])
        parameters["parameters"][0]["value"] = 64.0
        self.assertIn("different device", self.cli(*args, "--parameters", evidence("wrong-device",
                      parameters | {"device": 2}))[1]["error"]["message"])
        code, result = self.cli(*args, "--parameters", evidence("parameters", parameters))
        self.assertEqual(code, 0, result)
        self.assertEqual(result["verification"], "device_name_order_and_parameters")
        self.assertEqual(result["parameters_verified"], {"Out Hi": 64.0})

    def test_refresh_renames_removes_and_replaces_an_empty_snapshot(self):
        self.file("Rename.wav")
        self.file("Delete.wav")
        self.assertEqual(self.cli("refresh")[0], 0)
        (self.root / "Rename.wav").rename(self.root / "New.wav")
        (self.root / "Delete.wav").unlink()
        self.assertEqual(self.cli("refresh", "--root", "user")[0], 0)
        result = self.cli("search")[1]
        self.assertEqual([item["name"] for item in result["matches"]], ["New.wav"])
        self.assertEqual(result["roots"][0]["indexed_assets"], 1)
        (self.root / "New.wav").unlink()
        self.assertEqual(self.cli("refresh")[0], 0)
        result = self.cli("search")[1]
        self.assertEqual(result["matches"], [])
        self.assertEqual(result["roots"][0]["freshness"], "fresh")

    def test_failed_and_unreadable_roots_do_not_publish_partial_content(self):
        self.file("Original.wav")
        self.assertEqual(self.cli("refresh")[0], 0)
        baseline = self.cli("search")[1]["matches"][0]
        self.file("New.wav")
        denied = self.root / "Denied"
        denied.mkdir()
        healthy = self.parent / "Healthy"
        self.file("Other.wav", root=healthy)
        self.configure(user=(self.root, "user_library"), healthy=(healthy, "samples"),
                       missing=(self.parent / "Missing", "places"))
        real_scandir = os.scandir

        def scan_directory(path):
            if path == denied:
                raise PermissionError("Access denied")
            return real_scandir(path)

        with patch("liveops.library_scan.os.scandir", side_effect=scan_directory):
            status, refresh = self.cli("refresh")
            self.assertEqual(self.cli("search")[0], 0)
        self.assertEqual(status, 1)
        healthy, missing, user = refresh["roots"]
        self.assertEqual([item["status"] for item in (healthy, missing, user)], ["complete", "error", "partial"])
        self.assertEqual(user["issues"][0]["code"], "directory_unreadable")
        self.assertEqual(missing["issues"][0]["code"], "root_unavailable")
        search = self.cli("search")[1]
        self.assertEqual([item["freshness"] for item in search["roots"]], ["fresh", "unindexed", "stale"])
        self.assertEqual(search["matches"][1], baseline | {"freshness": "stale"})

    def test_root_changes_hide_prior_snapshots(self):
        self.file("Original.wav")
        self.assertEqual(self.cli("refresh")[0], 0)
        replacement = self.parent / "Replacement"
        self.file("Replacement.wav", root=replacement)
        self.configure(other=(replacement, "places"))
        self.assertEqual(self.cli("search")[1]["matches"], [])
        self.configure(user=(replacement, "places"))
        search = self.cli("search")[1]
        self.assertEqual(search["matches"], [])
        self.assertEqual(search["roots"][0]["freshness"], "unindexed")
        self.assertEqual(self.cli("refresh")[0], 0)
        self.assertEqual([item["name"] for item in self.cli("search")[1]["matches"]], ["Replacement.wav"])

    @unittest.skipUnless(os.name == "nt", "requires a Windows junction")
    def test_junctions_are_skipped_and_linked_root_ancestors_are_rejected(self):
        from _winapi import CreateJunction

        outside = self.parent / "Outside"
        self.file("Nested/External.wav", root=outside)
        link = self.root / "Junction"
        CreateJunction(str(outside), str(link))
        self.file("Local.wav")
        self.configure(user=(self.root, "user_library"), linked=(link / "Nested", "samples"))
        status, refresh = self.cli("refresh")
        self.assertEqual(status, 1)
        linked, user = refresh["roots"]
        self.assertEqual(linked["status"], "error")
        self.assertEqual(user["status"], "complete")
        self.assertEqual(linked["issues"], user["issues"])
        self.assertEqual(user["issues"][0]["code"], "link_skipped")
        self.assertEqual([item["name"] for item in self.cli("search")[1]["matches"]], ["Local.wav"])

    def test_entry_budget_exact_boundary_and_issue_limit(self):
        self.file("Old.wav")
        self.assertEqual(self.cli("refresh", "--max-entries", "1")[0], 0)
        self.file("New.wav")
        status, refresh = self.cli("refresh", "--max-entries", "1")
        self.assertEqual(status, 1)
        root, = refresh["roots"]
        self.assertEqual(root["entries_seen"], 1)
        self.assertEqual(root["issues"][0]["code"], "entry_limit")
        self.assertEqual([item["name"] for item in self.cli("search")[1]["matches"]], ["Old.wav"])

        report = ScanReport()
        for _ in range(105):
            report.issue(self.root, "entry_unavailable", "fixture")
        self.assertEqual((len(report.issues), report.issue_count), (100, 105))

    def test_ctrl_c_preserves_snapshot_and_does_not_queue_more_roots(self):
        self.file("Original.wav")
        self.assertEqual(self.cli("refresh")[0], 0)
        self.file("New.wav")
        self.configure(user=(self.root, "user_library"), z=(self.parent / "Never scanned", "places"))

        def interrupted(root, max_entries, report):
            asset = next(scan_assets(root, max_entries, report))
            for _ in range(512):
                yield asset
            raise KeyboardInterrupt

        with patch("liveops.library.scan_assets", side_effect=interrupted):
            status, output = self.cli("refresh")
        self.assertEqual(status, 130)
        self.assertEqual(output["status"], "cancelled")
        root, = output["roots"]
        self.assertEqual(root["last_attempt_status"], "cancelled")
        search = self.cli("search")[1]
        self.assertEqual([item["name"] for item in search["matches"]], ["Original.wav"])
        self.assertEqual([item["freshness"] for item in search["roots"]], ["stale", "unindexed"])
        self.assertIsNone(search["roots"][1]["last_attempt_status"])

    def test_overlapping_attempts_and_abandoned_staging(self):
        self.file("Old.wav")
        self.assertEqual(self.cli("refresh")[0], 0)
        config = load_config(self.config)
        root, = config.roots
        with open_index(config.index, writable=True) as abandoned:
            start_scan(abandoned, root, "abandoned", "2026-12-06T00:00:00Z")
        self.assertEqual(self.cli("search")[1]["roots"][0]["last_attempt_status"], "scanning")
        self.assertEqual(self.cli("search")[1]["matches"][0]["freshness"], "stale")

        timestamp = "2026-12-06T00:00:01Z"
        with open_index(config.index, writable=True) as older:
            start_scan(older, root, "older", timestamp)

            def overlapping_assets():
                yield from scan_assets(root, 100, ScanReport())
                self.assertEqual(self.cli("search")[1]["matches"][0]["name"], "Old.wav")
                (self.root / "Old.wav").rename(self.root / "New.wav")
                self.assertEqual(self.cli("refresh")[0], 0)

            stage_assets(older, overlapping_assets())
            published, _ = finish_scan(older, root, "older", "complete", timestamp, 1)
            self.assertFalse(published)
        self.assertEqual([item["name"] for item in self.cli("search")[1]["matches"]], ["New.wav"])

    def test_same_stem_configs_cannot_replace_each_others_index(self):
        self.file("Original.wav")
        alternate = self.parent / "Other samples"
        self.file("Other.wav", root=alternate)
        for primary_suffix, competing_suffix in ((".toml", ".cfg"), (".cfg", ".toml")):
            with self.subTest(primary_suffix=primary_suffix):
                stem = self.parent / f"catalog-{primary_suffix[1:]}"
                primary = stem.with_suffix(primary_suffix)
                primary.write_text(self.config.read_text(encoding="utf-8"), encoding="utf-8")
                competing = stem.with_suffix(competing_suffix)
                competing.write_text(
                    f"[roots.user]\npath = {json.dumps(alternate.name)}\nsource = 'user_library'\n",
                    encoding="utf-8",
                )
                self.assertEqual(self.cli("refresh", config=primary)[0], 0)
                for action in ("refresh", "search"):
                    status, result = self.cli(action, config=competing)
                    self.assertEqual(status, 1)
                    self.assertIn("another config filename", result["error"]["message"])
                matches = self.cli("search", config=primary)[1]["matches"]
                self.assertEqual([item["name"] for item in matches], ["Original.wav"])

    def test_legacy_index_stays_readable_and_only_matching_config_can_claim_it(self):
        self.file("Original.wav")
        config = load_config(self.config)
        root, = config.roots
        timestamp = "2026-12-06T00:00:00Z"
        with open_index(config.index, writable=True) as index:
            self.assertEqual(index.execute("PRAGMA user_version").fetchone()[0], 1)
            start_scan(index, root, "legacy", timestamp)
            stage_assets(index, scan_assets(root, 100, ScanReport()))
            finish_scan(index, root, "legacy", "complete", timestamp, 1)
        original = self.cli("search")[1]
        self.assertEqual([item["name"] for item in original["matches"]], ["Original.wav"])

        competing = self.config.with_suffix(".cfg")
        competing.write_text("[roots.user]\npath = 'Other samples'\nsource = 'user_library'\n", encoding="utf-8")
        self.assertEqual(self.cli("refresh", config=competing)[0], 1)
        self.assertEqual(self.cli("search")[1], original)
        self.assertEqual(self.cli("refresh")[0], 0)
        with closing(sqlite3.connect(config.index)) as index:
            self.assertEqual(index.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(self.cli("refresh", config=competing)[0], 1)
        self.assertEqual([item["name"] for item in self.cli("search")[1]["matches"]], ["Original.wav"])

    def test_handled_staging_failure_preserves_snapshot_and_respects_newer_attempt(self):
        self.file("Original.wav")
        self.assertEqual(self.cli("refresh")[0], 0)
        config = load_config(self.config)
        root, = config.roots

        def fail_after_new_attempt(db, assets):
            start_scan(db, root, "newer", "2026-12-06T00:00:00Z")
            raise sqlite3.OperationalError("fixture staging error")

        for superseded in (False, True):
            with self.subTest(superseded=superseded), patch(
                "liveops.library.stage_assets",
                side_effect=fail_after_new_attempt if superseded else sqlite3.OperationalError("fixture staging error"),
            ):
                status, error = self.cli("refresh")
                self.assertEqual(status, 1)
                self.assertEqual(error["error"], {"code": "index_unavailable", "message": "fixture staging error"})
                snapshot = self.cli("search")[1]
                self.assertEqual(snapshot["roots"][0]["last_attempt_status"], "scanning" if superseded else "error")
                self.assertEqual([(item["name"], item["freshness"]) for item in snapshot["matches"]],
                                 [("Original.wav", "stale")])

    def test_bad_arguments_config_and_index_are_reported(self):
        for action, args in (("search", ("--limit", "1001")), ("search", ("--offset", "-1")),
                             ("refresh", ("--max-entries", "0")), ("refresh", ("--root", "missing"))):
            with self.subTest(args=args):
                status, result = self.cli(action, *args)
                self.assertEqual(status, 2)
                self.assertIn("error", result)
        self.configure(user=(self.parent, "user_library"))
        self.assertEqual(self.cli("refresh")[1]["error"]["code"], "config")
        self.assertFalse(load_config(self.config).index.exists())
        self.configure(user=(self.root, "samples"))
        with closing(sqlite3.connect(load_config(self.config).index)) as index:
            index.execute("CREATE TABLE unrelated (value TEXT)")
        self.assertEqual(self.cli("refresh")[0], 1)
        self.assertEqual(self.cli("search")[1]["error"]["code"], "index_unavailable")

    def test_search_recovers_uncommitted_publication_after_process_exit(self):
        self.file("Old.wav")
        self.assertEqual(self.cli("refresh")[0], 0)
        config = load_config(self.config)
        root, = config.roots
        with open_index(config.index, writable=True) as index:
            start_scan(index, root, "interrupted", "2026-12-06T00:00:00Z")

        process = subprocess.run([sys.executable, "-c", """
import os
import sqlite3
import sys

db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute('PRAGMA cache_size = 2')
db.execute('BEGIN IMMEDIATE')
db.execute('DELETE FROM assets')
db.execute('UPDATE roots SET asset_count = 0, attempt_status = ?', ('complete',))
db.execute('CREATE TABLE dirty_pages AS SELECT zeroblob(131072)')
os._exit(0)
""", str(config.index)], capture_output=True, text=True, timeout=15)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertTrue(config.index.with_name(config.index.name + "-journal").exists())
        status, search = self.cli("search")
        self.assertEqual(status, 0, search)
        self.assertEqual([item["name"] for item in search["matches"]], ["Old.wav"])
        self.assertEqual(search["matches"][0]["freshness"], "stale")

    def test_malformed_and_missing_config(self):
        for contents in ("invalid toml", "[roots.user]\npath = 'x'\nsource = []", "[roots]"):
            with self.subTest(contents=contents):
                self.config.write_text(contents, encoding="utf-8")
                status, result = self.cli("search")
                self.assertEqual(status, 2)
                self.assertEqual(result["error"]["code"], "config")
        self.config.unlink()
        self.assertEqual(self.cli("refresh")[0], 2)
