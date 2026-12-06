from contextlib import redirect_stdout
import errno
import gzip
from io import StringIO
import json
import os
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.sax.saxutils import quoteattr

from liveops.cli import main
from liveops.project_archive import _manifest


class ProjectArchiveTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.project = self.root / "Original Project"
        self.archive = self.root / "Archive"
        self.restored = self.root / "Restored Project"
        (self.project / "Ableton Project Info").mkdir(parents=True)
        (self.project / "Samples").mkdir()
        (self.project / "First.als").write_bytes(b"opaque original one")
        (self.project / "Second.als").write_bytes(b"opaque original two")

    def command(self, action, source, destination, *args):
        output = StringIO()
        with redirect_stdout(output):
            code = main(["archive", action, "--root", str(self.root), "--source", str(source),
                         "--destination", str(destination), "--json", *args])
        return code, json.loads(output.getvalue())

    def publish(self, action, source, destination):
        code, preview = self.command(action, source, destination)
        self.assertEqual(code, 0, preview)
        self.assertEqual(preview["dependencies"], "unknown")
        self.assertFalse(destination.exists())
        return self.command(action, source, destination, "--apply", preview["preview_id"])

    def test_round_trip_and_reject_corrupt_archive(self):
        self.assertEqual(self.publish("snapshot", self.project, self.archive)[0], 0)
        self.assertEqual(self.publish("restore", self.archive, self.restored)[0], 0)
        for name in ("First.als", "Second.als"):
            self.assertEqual((self.project / name).read_bytes(), (self.restored / name).read_bytes())
        self.assertTrue((self.restored / "Samples").is_dir())
        (self.archive / "project" / "First.als").write_bytes(b"corrupt")
        code, result = self.command("restore", self.archive, self.root / "Other restore")
        self.assertEqual(code, 1)
        self.assertIn("manifest", result["error"]["message"])

    def test_changed_source_and_destination_collision_leave_original(self):
        preview = self.command("snapshot", self.project, self.archive)[1]
        (self.project / "First.als").write_bytes(b"edited")
        apply = ("--apply", preview["preview_id"])
        self.assertEqual(self.command("snapshot", self.project, self.archive, *apply)[0], 1)
        self.assertFalse(self.archive.exists())
        self.archive.mkdir()
        self.assertEqual(self.command("snapshot", self.project, self.archive)[0], 1)
        self.assertEqual((self.project / "First.als").read_bytes(), b"edited")

    def test_disk_full_and_interrupt_leave_no_published_snapshot(self):
        preview = self.command("snapshot", self.project, self.archive)[1]
        for error, status in ((OSError(errno.ENOSPC, "disk full"), 1), (KeyboardInterrupt(), 130)):
            with self.subTest(status=status), patch("liveops.project_archive.shutil.copy2", side_effect=error):
                code, _ = self.command("snapshot", self.project, self.archive, "--apply", preview["preview_id"])
                self.assertEqual(code, status)
            self.assertFalse(self.archive.exists())
            self.assertEqual(list(self.root.glob(".liveops-stage-*")), [])
            self.assertEqual((self.project / "First.als").read_bytes(), b"opaque original one")

    def test_publish_stops_on_concurrent_changes(self):
        for change in ("source", "destination"):
            with self.subTest(change=change):
                target = self.root / change
                preview = self.command("snapshot", self.project, target)[1]

                def change_during_copy(source, destination, **options):
                    copy2(source, destination, **options)
                    if source.name != "Second.als":
                        return
                    if change == "source":
                        (self.project / "First.als").write_bytes(b"concurrent edit")
                    else:
                        target.mkdir()

                with patch("liveops.project_archive.shutil.copy2", side_effect=change_during_copy):
                    code, _ = self.command("snapshot", self.project, target, "--apply", preview["preview_id"])
                self.assertEqual(code, 1)
                self.assertEqual(list(self.root.glob(".liveops-stage-*")), [])
                if change == "destination":
                    self.assertEqual(list(target.iterdir()), [])
                else:
                    self.assertFalse(target.exists())
                self.assertEqual((self.project / "First.als").read_bytes(), b"concurrent edit")

    def test_retirement_requires_review_and_matching_snapshot_restore_and_preview(self):
        self.assertEqual(self.publish("snapshot", self.project, self.archive)[0], 0)
        self.assertEqual(self.publish("restore", self.archive, self.restored)[0], 0)
        retired = self.root / "Original Project (Retired)"
        evidence = ("--archive", str(self.archive), "--restored", str(self.restored))
        code, preview = self.command("retire", self.project, retired, *evidence)
        self.assertEqual(code, 0)
        self.assertEqual(preview["status"], "preview")
        self.assertTrue(self.project.is_dir())
        self.assertFalse(retired.exists())

        apply = ("--apply", preview["preview_id"])
        code, result = self.command("retire", self.project, retired, *evidence, *apply)
        self.assertEqual(code, 1)
        self.assertIn("--confirm-reviewed", result["error"]["message"])
        confirmed = (*evidence, *apply, "--confirm-reviewed")
        self.assertEqual(self.command("retire", self.project, self.root / "Other name", *confirmed)[0], 1)
        retired.mkdir()
        self.assertEqual(self.command("retire", self.project, retired, *confirmed)[0], 1)
        retired.rmdir()
        for project in (self.project, self.restored, self.archive / "project"):
            path = project / "First.als"
            original = path.read_bytes()
            path.write_bytes(b"changed")
            with self.subTest(project=project):
                self.assertEqual(self.command("retire", self.project, retired, *confirmed)[0], 1)
                self.assertTrue(self.project.is_dir())
                self.assertFalse(retired.exists())
            path.write_bytes(original)

        code, result = self.command("retire", self.project, retired, *confirmed)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["status"], "retired")
        self.assertFalse(self.project.exists())
        self.assertEqual((retired / "First.als").read_bytes(), (self.restored / "First.als").read_bytes())
        retired.rename(self.project)
        self.assertEqual((self.project / "Second.als").read_bytes(), b"opaque original two")

    def test_retirement_rechecks_verified_entries_before_rename(self):
        relative = Path("Samples", "Kick.wav")
        (self.project / relative).write_bytes(b"kick")
        self.assertEqual(self.publish("snapshot", self.project, self.archive)[0], 0)
        self.assertEqual(self.publish("restore", self.archive, self.restored)[0], 0)
        retired = self.root / "Retired"
        evidence = ("--archive", str(self.archive), "--restored", str(self.restored))
        code, preview = self.command("retire", self.project, retired, *evidence)
        self.assertEqual(code, 0, preview)

        for path in (self.project / relative, self.restored / relative,
                     self.archive / "project" / relative, self.archive / "manifest.json"):
            original = path.read_bytes()
            info = path.stat()

            def edit_after_hashing(project, observed=None):
                manifest = _manifest(project, observed)
                if project == self.project:
                    path.write_bytes(b"X" + original[1:])
                    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 1_000_000_000))
                return manifest

            with (
                self.subTest(path=path),
                patch("liveops.project_archive._manifest", side_effect=edit_after_hashing),
                patch.object(Path, "rename") as rename,
            ):
                code, result = self.command("retire", self.project, retired, *evidence,
                                            "--apply", preview["preview_id"], "--confirm-reviewed")
                self.assertEqual(code, 1, result)
                self.assertIn("verified entry changed", result["error"]["message"])
                self.assertIn(str(path), result["error"]["message"])
                rename.assert_not_called()
            path.write_bytes(original)
        self.assertTrue(self.project.is_dir())
        self.assertFalse(retired.exists())

    def test_retirement_preserves_both_directories_on_late_collision(self):
        self.assertEqual(self.publish("snapshot", self.project, self.archive)[0], 0)
        self.assertEqual(self.publish("restore", self.archive, self.restored)[0], 0)
        retired = self.root / "Retired"
        evidence = ("--archive", str(self.archive), "--restored", str(self.restored))
        code, preview = self.command("retire", self.project, retired, *evidence)
        self.assertEqual(code, 0, preview)
        rename = Path.rename

        def late_collision(source, destination):
            self.assertEqual((source.resolve(), destination.resolve()), (self.project, retired))
            retired.mkdir()
            (retired / "Existing.als").write_bytes(b"existing destination")
            return rename(source, destination)

        with patch.object(Path, "rename", late_collision):
            code, result = self.command("retire", self.project, retired, *evidence,
                                        "--apply", preview["preview_id"], "--confirm-reviewed")
        self.assertEqual(code, 1, result)
        self.assertEqual(result["error"]["code"], "archive_unavailable")
        self.assertEqual((self.project / "First.als").read_bytes(), b"opaque original one")
        self.assertEqual((retired / "Existing.als").read_bytes(), b"existing destination")

    def test_dependency_report_distinguishes_known_media_and_runtime_requirements(self):
        internal = self.project / "Samples" / "Kick.wav"
        internal.write_bytes(b"kick")
        external = self.root / "External.wav"
        external.write_bytes(b"external")
        output = StringIO()
        with redirect_stdout(output):
            code = main(["archive", "dependencies", "--project", str(self.project), "--json",
                         "--media", "Samples/Kick.wav", "--media", str(external),
                         "--media", "Samples/Missing.wav", "--media", "Samples",
                         "--requires", "plugin:Example Synth", "--requires", "pack:Example Pack"])
        self.assertEqual(code, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["coverage"], "supplied_references")
        self.assertEqual([item["status"] for item in result["media"]], ["internal", "external", "missing", "unknown"])
        self.assertEqual([item["status"] for item in result["runtime_requirements"]], ["unknown", "unknown"])

    def test_saved_media_checks_collected_path_and_fallback_independently(self):
        (self.project / "Samples" / "Kick.wav").write_bytes(b"collected")
        fallback = self.root / "Former location" / "Kick.wav"
        recorded = f"""
            <FileRef><RelativePathType Value="3"/><RelativePath Value="Samples/Kick.wav"/>
                <Path Value={quoteattr(str(fallback))}/></FileRef>
        """
        contents = f"""
            <Ableton><LiveSet>{recorded}{recorded}
                <FileRef><RelativePathType Value="2"/><RelativePath Value="Other/Kick.wav"/></FileRef>
            </LiveSet></Ableton>
        """
        (self.project / "First.als").write_bytes(gzip.compress(contents.encode()))
        output = StringIO()
        with redirect_stdout(output):
            code = main(["archive", "dependencies", "--project", str(self.project),
                         "--set", "First.als", "--set", "Second.als", "--json"])
        self.assertEqual(code, 1)
        observed, unavailable = json.loads(output.getvalue())["saved_sets"]
        self.assertEqual(observed["status"], "observed")
        unknown, collected = observed["references"]
        self.assertEqual(unknown["relative"]["status"], "unknown")
        self.assertEqual(collected["relative"]["status"], "internal")
        self.assertEqual(collected["relative"]["reference"], "Samples/Kick.wav")
        self.assertEqual(collected["absolute"]["status"], "missing")
        self.assertEqual(collected["absolute"]["path"], str(fallback))
        self.assertEqual(unavailable["status"], "unavailable")
