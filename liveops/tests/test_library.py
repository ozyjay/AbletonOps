from contextlib import closing, redirect_stderr, redirect_stdout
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
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(["library", action, "--config", str(config or self.config), "--json", *args])
        return status, json.loads(stdout.getvalue())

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
