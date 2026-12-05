from contextlib import nullcontext, redirect_stdout
from datetime import UTC, datetime
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from liveops import __version__
from liveops.cli import main
from liveops.inventory import scan


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.parent = Path(temp).resolve()
        self.root = self.parent / "Inventory root"
        self.root.mkdir()

    def file(self, relative_path):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"opaque fixture")
        return path

    def project(self, relative_path):
        path = self.root / relative_path
        (path / "Ableton Project Info").mkdir(parents=True)
        return path

    def cli(self, *args):
        process = subprocess.run(
            [sys.executable, "-m", "liveops", "list-sets", *args],
            cwd=self.parent, capture_output=True, text=True, encoding="utf-8", timeout=15,
        )
        return process, json.loads(process.stdout)

    def test_version_prints_package_version_without_scanning(self):
        stdout = StringIO()
        with patch("liveops.cli.scan") as scan_root, redirect_stdout(stdout):
            with self.assertRaises(SystemExit) as exit_status:
                main(["--version"])
        self.assertEqual(exit_status.exception.code, 0)
        self.assertEqual(stdout.getvalue(), f"liveops {__version__}\n")
        scan_root.assert_not_called()

    def test_projects_and_loose_sets_are_distinct_and_scan_is_read_only(self):
        project = self.project("Groove Project")
        working = self.file("Groove Project/Take.als")
        alternate = self.file("Groove Project/Versions/Alternate.ALS")
        loose = self.file("Take.als")
        self.file("Groove Project/ignore.wav")
        self.file("Groove Project/Ableton Project Info/internal.als")
        self.file("Loose/Ableton Project Info")  # A file does not mark a Project.
        another_loose = self.file("Loose/Second.als")
        before = {
            path: (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
            for path in self.root.rglob("*")
        }

        process, result = self.cli("--root", self.root.name, "--json")

        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stderr, "")
        self.assertEqual(len(process.stdout.splitlines()), 1)
        self.assertEqual(result["root"], str(self.root))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["issues"], [])
        self.assertEqual([record["path"] for record in result["projects"]], [str(project)])
        record, = result["projects"]
        self.assertEqual([item["path"] for item in record["sets"]], [str(working), str(alternate)])
        self.assertEqual([item["path"] for item in result["loose_sets"]], [str(another_loose), str(loose)])
        self.assertEqual(record["sets"][0]["size_bytes"], len(before[working][1]))
        modified_at = datetime.fromisoformat(record["sets"][0]["modified_at"])
        self.assertEqual(modified_at.tzinfo, UTC)
        self.assertAlmostEqual(modified_at.timestamp(), before[working][0] / 1e9, places=5)
        self.assertEqual({
            path: (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
            for path in self.root.rglob("*")
        }, before)

    def test_nearest_project_empty_projects_and_backup_scope(self):
        outer = self.project("Outer")
        nested = self.project("Outer/Nested")
        empty = self.project("Empty")
        working = self.file("Outer/Take.als")
        nested_set = self.file("Outer/Nested/Take.als")
        working_in_backup_named_folder = self.file("Outer/Versions/Backup/Alternate.als")
        backup = self.file("Outer/Backup/2026/Take.als")
        self.file("Outer/Backup/2026/Ableton Project Info/internal.als")
        loose = self.file("Backup/Loose.als")

        default_scan = scan(self.root)
        self.assertEqual(default_scan["status"], "complete")
        self.assertEqual([item["path"] for item in default_scan["projects"]], [str(empty), str(outer), str(nested)])
        self.assertEqual(default_scan["projects"][0]["sets"], [])
        self.assertEqual(default_scan["projects"][1]["backup_sets"], [])
        process, result = self.cli("--root", str(self.root), "--include-backups")
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertGreater(len(process.stdout.splitlines()), 1)
        _, outer_record, nested_record = result["projects"]
        self.assertEqual([item["path"] for item in outer_record["sets"]],
                         [str(working), str(working_in_backup_named_folder)])
        self.assertEqual([item["path"] for item in outer_record["backup_sets"]], [str(backup)])
        self.assertEqual([item["path"] for item in nested_record["sets"]], [str(nested_set)])
        self.assertEqual([item["path"] for item in result["loose_sets"]], [str(loose)])
        self.assertEqual(scan(nested)["projects"], [nested_record])

    @unittest.skipUnless(os.name == "nt", "requires a Windows junction")
    def test_junction_outside_root_is_skipped(self):
        from _winapi import CreateJunction

        outside = self.parent / "Outside"
        outside.mkdir()
        (outside / "External.als").touch()
        junction = self.root / "External library"
        CreateJunction(str(outside), str(junction))
        local_set = self.file("Local.als")

        process, result = self.cli("--root", str(self.root), "--json")

        self.assertEqual(process.returncode, 1, process.stderr)
        self.assertEqual(result["status"], "partial")
        self.assertEqual([item["path"] for item in result["loose_sets"]], [str(local_set)])
        self.assertEqual([(issue["path"], issue["code"]) for issue in result["issues"]],
                         [(str(junction), "link_skipped")])

    def test_unreadable_directory_and_vanishing_entry_preserve_visible_results(self):
        readable = self.file("Keep.als")
        denied = self.root / "Blocked"
        denied.mkdir()
        vanished = self.root / "Vanished.als"
        missing_entry = Mock(name="missing_entry", path=str(vanished))
        missing_entry.name = vanished.name
        missing_entry.stat.side_effect = FileNotFoundError("Vanished during scan")
        real_scandir = os.scandir

        def scan_directory(path):
            if path == denied:
                raise PermissionError("Access denied")
            if path == self.root:
                with real_scandir(path) as entries:
                    return nullcontext(iter([*entries, missing_entry]))
            return real_scandir(path)

        with patch("liveops.inventory.os.scandir", side_effect=scan_directory):
            result = scan(self.root)

        self.assertEqual(result["status"], "partial")
        self.assertEqual([item["path"] for item in result["loose_sets"]], [str(readable)])
        self.assertEqual([(issue["path"], issue["code"]) for issue in result["issues"]],
                         [(str(denied), "directory_unreadable"), (str(vanished), "entry_unavailable")])

    def test_empty_root_unusable_root_and_invalid_arguments(self):
        process, result = self.cli("--root", str(self.root))
        self.assertEqual(process.returncode, 0)
        self.assertEqual(result["loose_sets"], [])

        file_path = self.file("Set.als")
        for path in (self.root / "Missing", file_path):
            with self.subTest(path=path):
                process, result = self.cli("--root", str(path), "--json")
                self.assertEqual(process.returncode, 1)
                self.assertEqual(result["status"], "error")
                self.assertEqual(result["issues"][0]["code"], "root_unavailable")

        for args in ([], ["--root", str(self.root), "--root", str(self.root)]):
            with self.subTest(args=args):
                process, result = self.cli(*args, "--json")
                self.assertEqual(process.returncode, 2)
                self.assertEqual(result["error"]["code"], "usage")
                self.assertTrue(process.stderr)


if __name__ == "__main__":
    unittest.main()
