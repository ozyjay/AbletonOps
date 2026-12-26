import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from liveops.cli import build_parser, dispatch
from liveops.render_windows import DialogError


class PackDownloadTests(unittest.TestCase):
    def test_reviewed_pack_attempt_is_durable_and_readback_never_replays(self):
        pack = "Granulator III"
        session = {"window": "13", "process": "42", "started": "123"}
        offer = session | {"row": "1.2.3", "label": pack + ", press Enter to start downloading"}
        parser = build_parser()

        def run(action, *arguments):
            return dispatch(parser.parse_args(["library", action, *map(str, arguments), "--json"]))

        with TemporaryDirectory() as directory, patch.dict("os.environ", {"LOCALAPPDATA": directory}), \
                patch("liveops.pack_download.WindowsLiveDialog") as factory:
            adapter = factory.return_value
            adapter.preview_pack_download.return_value = offer
            plan, code = run("plan-pack-download", "--pack", pack)
            self.assertEqual((code, plan["status"], plan["pack"]), (0, "preview", pack))
            adapter.submit_pack_download.assert_not_called()
            path = Path(directory) / "pack-plan.json"
            args = ("--plan", path, "--expected-plan-id", plan["id"])
            path.write_text(json.dumps(plan | {"pack": "Different Pack"}), encoding="utf-8")
            self.assertEqual(run("apply-pack-download", *args)[1], 1)
            path.write_text(json.dumps(plan), encoding="utf-8")
            self.assertEqual(run("verify-pack-download", *args)[1], 1)
            adapter.observe_pack_download.assert_not_called()

            adapter.submit_pack_download.side_effect = DialogError("Missing reply.", uncertain=True)
            unknown, code = run("apply-pack-download", *args)
            self.assertEqual((unknown["status"], code), ("dispatch_unknown", 1))
            adapter.submit_pack_download.assert_called_once_with(pack, offer)
            replay, code = run("apply-pack-download", *args)
            self.assertEqual((replay["error"]["code"], code), ("pack_download_unavailable", 1))
            second, _ = run("plan-pack-download", "--pack", pack)
            second_path = Path(directory) / "second-plan.json"
            second_path.write_text(json.dumps(second), encoding="utf-8")
            second_args = ("--plan", second_path, "--expected-plan-id", second["id"])
            self.assertEqual(run("apply-pack-download", *second_args)[1], 1)
            self.assertEqual(adapter.submit_pack_download.call_count, 1)

            groups = {"updates": {"count": 1, "labels": [offer["label"]]}}
            adapter.observe_pack_download.return_value = {"session": session, "groups": groups}
            result, code = run("verify-pack-download", *args)
            self.assertEqual((result["status"], result["download_state"], code), ("unverified", "available", 1))
            groups["updates"]["labels"] = [pack + ", press Enter to pause downloading"]
            result, code = run("verify-pack-download", *args)
            self.assertEqual((result["status"], result["download_state"], code), ("verified", "downloading", 0))
            self.assertEqual(adapter.submit_pack_download.call_count, 1)

    def test_definitive_rejection_and_acknowledged_dispatch_are_distinct(self):
        pack = "Granulator III"
        offer = {"window": "1", "process": "2", "started": "3", "row": "4",
                 "label": pack + ", press Enter to start downloading"}
        parser = build_parser()
        with TemporaryDirectory() as directory, patch.dict("os.environ", {"LOCALAPPDATA": directory}), \
                patch("liveops.pack_download.WindowsLiveDialog") as factory:
            adapter = factory.return_value
            adapter.preview_pack_download.return_value = offer
            adapter.submit_pack_download.side_effect = [
                DialogError("The reviewed update row changed."), {"status": "submitted"},
            ]
            for expected, exit_code in (("rejected", 1), ("submitted", 0)):
                plan, _ = dispatch(parser.parse_args(["library", "plan-pack-download", "--pack", pack]))
                path = Path(directory) / "review.json"
                path.write_text(json.dumps(plan), encoding="utf-8")
                arguments = ["library", "apply-pack-download", "--plan", str(path),
                             "--expected-plan-id", plan["id"]]
                result, code = dispatch(parser.parse_args(arguments))
                self.assertEqual((result["status"], code), (expected, exit_code))
            adapter.observe_pack_download.assert_not_called()
