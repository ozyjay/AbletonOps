from contextlib import nullcontext, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from liveops.cli import main
from liveops.render_windows import DialogError
from liveops.set_open import EXE, SetOpenError


class SetOpenTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.target = self.root / "Project" / "Same name.als"
        self.other = self.root / "Other" / self.target.name
        for path in (self.target, self.other):
            path.parent.mkdir()
            path.write_bytes(b"synthetic Set")
        self.log = self.root / "Log.txt"
        self.log.touch()
        self.plan = self.root / "plan.json"

    def call(self, action, *args, expected=0):
        output = StringIO()
        with redirect_stdout(output):
            status = main(["set", action, *map(str, args), "--json"])
        result = json.loads(output.getvalue())
        self.assertEqual(status, expected, result)
        return result

    def append(self, *events):
        with self.log.open("a", encoding="utf-8") as stream:
            for event in events:
                stream.write(f"2026-12-06T19:43:29.0: info: {event}\n")

    def complete_open(self, path):
        self.append(f'Loading document "{path}"', "Loaded document was created by Ableton Live 12.4.16",
                    "Default App: Begin ExchangeDocument", "Default App: End ExchangeDocument")

    def preview(self):
        self.plan.write_text(json.dumps(self.call("plan-open", "--root", self.root, "--set", self.target,
                                                 "--log", self.log)), encoding="utf-8")

    def test_verify_requires_fresh_exchange_of_the_exact_path(self):
        self.complete_open(self.target)
        self.preview()
        self.assertEqual(self.call("verify-open", "--plan", self.plan, expected=1)["status"], "open_unverified")
        self.complete_open(self.other)
        self.assertEqual(self.call("verify-open", "--plan", self.plan, expected=1)["status"], "open_unverified")
        self.append(f'Loading document "{self.target}"', "Loaded document was created by Ableton Live 12.4.16",
                    "Default App: Begin ExchangeDocument")
        self.assertEqual(self.call("verify-open", "--plan", self.plan, expected=1)["status"], "open_unverified")
        self.append("Default App: End ExchangeDocument")
        opened = self.call("verify-open", "--plan", self.plan)
        self.assertEqual(opened["status"], "open_observed")
        self.append("Unrelated log entry")
        self.assertEqual(self.call("verify-open", "--plan", self.plan)["observation_id"], opened["observation_id"])
        self.complete_open(self.target)
        reopened = self.call("verify-open", "--plan", self.plan)
        self.assertNotEqual(reopened["observation_id"], opened["observation_id"])
        self.append("Default App: Begin OnQuit")
        self.assertEqual(self.call("verify-open", "--plan", self.plan, expected=1)["status"], "open_unverified")

    def test_observation_id_identifies_the_exchange_across_checkpoints(self):
        self.preview()
        early_plan = self.plan.read_text(encoding="utf-8")
        self.append("An unrelated entry with Unicode \u266b")
        self.preview()
        self.complete_open(self.target)
        later = self.call("verify-open", "--plan", self.plan)
        rejected = self.call("verify-open", "--plan", self.plan, "--expected-plan-id",
                             json.loads(early_plan)["id"], expected=1)
        self.assertIn("approved plan ID", rejected["error"]["message"])
        self.plan.write_text(early_plan, encoding="utf-8")
        self.assertEqual(self.call("verify-open", "--plan", self.plan), later)

    def test_new_invalidates_the_open_before_the_document_exchange(self):
        self.preview()
        self.complete_open(self.target)
        self.assertEqual(self.call("verify-open", "--plan", self.plan)["status"], "open_observed")
        self.append("Default App: Begin OnNew")
        self.assertEqual(self.call("verify-open", "--plan", self.plan, expected=1)["status"], "open_unverified")

    def test_loading_track_defaults_preserves_the_completed_set_exchange(self):
        self.preview()
        self.complete_open(self.target)
        opened = self.call("verify-open", "--plan", self.plan)
        self.append(f'Loading document "{self.root / "Default MIDI Track.als"}"')
        self.assertEqual(self.call("verify-open", "--plan", self.plan), opened)
        self.append(f'Default App: Open document: "{self.other}"')
        self.assertEqual(self.call("verify-open", "--plan", self.plan, expected=1)["status"], "open_unverified")

    def test_verify_rejects_log_truncation_or_changed_target(self):
        self.complete_open(self.target)
        self.preview()
        self.log.write_text("", encoding="utf-8")
        result = self.call("verify-open", "--plan", self.plan, expected=1)
        self.assertIn("truncated", result["error"]["message"])
        self.target.write_bytes(b"a changed Set")
        result = self.call("verify-open", "--plan", self.plan, expected=1)
        self.assertIn("target Set changed", result["error"]["message"])

    def test_cold_open_refuses_running_live_and_dispatches_once_from_closed(self):
        self.preview()
        executable = self.root / EXE
        executable.touch()
        args = ("apply-open", "--plan", self.plan, "--live-executable", executable)
        with patch("liveops.set_open._cold_launch_lock", nullcontext), patch("liveops.set_open.subprocess.Popen") as run:
            with patch("liveops.set_open._require_live_closed", side_effect=SetOpenError("Close Live first.")):
                self.assertEqual(self.call(*args, expected=1)["status"], "rejected")
            run.assert_not_called()

            def launch(argv, **_options):
                self.assertEqual(argv, [executable, self.target])
                self.complete_open(self.target)
                return Mock(pid=42, **{"poll.return_value": None})

            run.side_effect = launch
            self.append("Unrelated entry between preview and launch")
            with patch("liveops.set_open._require_live_closed"):
                opened = self.call(*args)
            self.assertEqual(opened["status"], "open_observed")
            self.assertEqual(self.call("verify-open", "--plan", self.plan)["observation_id"],
                             opened["observation_id"])
            run.assert_called_once()

    def test_prepared_open_rejects_changed_dialog_and_verifies_exact_exchange(self):
        state = {"title": "Previous - Ableton Live 12 Suite", "dialog": "42"}
        plan_args = ("plan-open", "--root", self.root, "--set", self.target, "--log", self.log, "--from-set")
        with (
            patch("liveops.set_open.WindowsLiveDialog") as dialog_class,
            patch("liveops.set_open._cold_launch_lock", nullcontext),
        ):
            dialog = dialog_class.return_value
            dialog.observe_open.return_value = state
            dirty = self.call(*plan_args, "Previous*", expected=1)
            self.assertIn("unsaved changes", dirty["error"]["message"])
            plan = self.call(*plan_args, "Previous")
            self.plan.write_text(json.dumps(plan), encoding="utf-8")
            apply = ("apply-open", "--plan", self.plan)
            dialog.observe_open.return_value = state | {"dialog": "other"}
            self.assertEqual(self.call(*apply, expected=1)["status"], "rejected")
            dialog.dispatch_open.assert_not_called()
            dialog.observe_open.return_value = state
            wrong = self.call(*apply, "--expected-plan-id", "wrong", expected=1)
            self.assertIn("approved plan ID", wrong["error"]["message"])
            dialog.dispatch_open.assert_not_called()
            dialog.dispatch_open.side_effect = lambda *_: self.complete_open(self.target)
            self.append("Unrelated entry between preview and Open")
            opened = self.call(*apply, "--expected-plan-id", plan["id"])
            self.assertEqual(opened["status"], "open_observed")
            self.assertEqual(self.call("verify-open", "--plan", self.plan)["observation_id"],
                             opened["observation_id"])
            dialog.dispatch_open.assert_called_once_with("Previous", state, self.target)

            dialog.dispatch_open.reset_mock()
            dialog.dispatch_open.side_effect = DialogError("Lost Open result.", uncertain=True)
            self.assertEqual(self.call(*apply, expected=1)["status"], "open_unverified")
            dialog.dispatch_open.assert_called_once_with("Previous", state, self.target)
