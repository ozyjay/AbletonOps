import unittest
from unittest.mock import patch

from liveops.cli import build_parser, dispatch
from liveops.render_windows import DialogError


class PackStatusTests(unittest.TestCase):
    def test_pack_status_marks_hidden_groups_unknown(self):
        args = build_parser().parse_args(["library", "pack-status", "--json"])
        with patch("liveops.pack_status.WindowsLiveDialog") as adapter:
            observe = adapter.return_value.observe_pack_status
            observe.return_value = {
                "updates": {"count": 1, "labels": ["Granulator III, press Enter to start downloading"]},
            }
            report, status = dispatch(args)
            self.assertEqual(status, 0)
            self.assertEqual(report["updates"], {
                "coverage": "complete", "reported_count": 1, "reason": None,
                "items": [{"name": "Granulator III", "download_state": "available"}],
            })
            self.assertEqual(report["downloads"], {
                "coverage": "unknown", "reported_count": None, "reason": "group_unobserved", "items": [],
            })
            observe.assert_called_once_with()

            observe.return_value = {"updates": {"count": 1, "labels": []},
                                    "downloads": {"count": 1, "labels": ["Another Pack (paused)"]}}
            report, status = dispatch(args)
            self.assertEqual(status, 0)
            self.assertEqual(report["updates"]["coverage"], "partial")
            self.assertEqual(report["downloads"]["items"][0]["download_state"], "unknown")

            observe.return_value = {"updates": {"count": 0, "labels": ["Unexpected row"]}}
            self.assertEqual(dispatch(args)[1], 1)
            observe.side_effect = DialogError("Show Packs.")
            report, status = dispatch(args)
            self.assertEqual((report["error"]["code"], status), ("pack_status_unavailable", 1))
