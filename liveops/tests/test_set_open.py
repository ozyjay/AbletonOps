from contextlib import nullcontext, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from liveops.cli import main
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
        self.assertEqual(self.call("verify-open", "--plan", self.plan)["status"], "open_observed")
        self.append("Default App: Begin OnQuit")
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
            with patch("liveops.set_open._require_live_closed"):
                self.assertEqual(self.call(*args)["status"], "open_observed")
            run.assert_called_once()
