from contextlib import nullcontext, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from liveops.cli import main


class NativeInsertTests(unittest.TestCase):
    def test_lost_reply_requires_independent_read_back_and_prevents_replay(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        config = root / "library.toml"
        library = root / "projects"
        library.mkdir()
        config.write_text("[roots.projects]\npath = 'projects'\nsource = 'projects'\n", encoding="utf-8")
        fixture = library / "Fixture.als"
        fixture.touch()
        open_plan = root / "open.json"
        open_plan.touch()
        saved_plan = root / "load.json"

        def cli(action, *args, expected=0):
            output = StringIO()
            with redirect_stdout(output):
                status = main(["library", action, "--config", str(config), "--json", *map(str, args)])
            result = json.loads(output.getvalue())
            self.assertEqual(status, expected, result)
            return result

        item = {"id": "live-analog", "name": "Analog", "folder": False, "source_key": "key", "has_exact_reference": True}
        page = {"protocol": 2, "scope": "instruments", "observation": "host", "generation": "g", "coverage": "complete",
                "reason": None, "cursor": None, "offset": 0, "items": [item]}
        preview = {"protocol": 1, "item": item, "class_name": "UltraAnalog", "track_index": 1,
                   "before": {"path": str(fixture), "chains": [{"name": "MIDI", "devices": []}]}}
        bridge = Mock()
        bridge.saved_path.return_value = fixture
        bridge.browser_page.return_value = page
        bridge.native_load_preview.return_value = preview
        bridge.native_load_submit.return_value = {"status": "dispatch_unknown"}
        bridge.native_load_observe.side_effect = [{"status": "unverified", "reason": "expected_one_append"},
                                                 {"status": "verified", "device": {"id": 42, "name": "Analog"}}]
        opened = {"status": "open_observed", "set": str(fixture), "observation_id": "fresh"}
        with (patch("liveops.cli.refresh_browser", side_effect=self._refresh_with(bridge)),
              patch("liveops.native_load.verify_set_open", return_value=opened) as opened_read,
              patch("liveops.browser_library.verify_set_open", return_value=opened),
              patch("liveops.browser_library.open_bridge", side_effect=lambda _: nullcontext(bridge)),
              patch("liveops.native_load.open_bridge", side_effect=lambda _: nullcontext(bridge))):
            cli("browser-refresh", "--scope", "instruments")
            catalogue = cli("browser-search", "Analog")["matches"][0]["id"]
            resolved = cli("browser-resolve", "--id", catalogue, "--set-open-plan", open_plan)
            self.assertEqual((resolved["status"], resolved["item"]["id"]), ("resolved", catalogue))
            plan = cli("plan-native-insert", "--item", catalogue, "--track", "MIDI", "--set-open-plan", open_plan)
            saved_plan.write_text(json.dumps(plan), encoding="utf-8")
            arguments = ("--plan", saved_plan, "--expected-plan-id")
            cli("apply-native-insert", *arguments, "wrong", expected=1)
            bridge.native_load_submit.assert_not_called()
            self.assertEqual(cli("apply-native-insert", *arguments, plan["id"], expected=1)["status"], "dispatch_unknown")
            cli("apply-native-insert", *arguments, plan["id"], expected=1)
            self.assertEqual(cli("verify-native-insert", *arguments, plan["id"], expected=1)["status"], "unverified")
            cli("apply-native-insert", *arguments, plan["id"], expected=1)
            self.assertEqual(cli("verify-native-insert", *arguments, plan["id"])["status"], "verified")
            opened_read.return_value = opened | {"observation_id": "reopened"}
            cli("apply-native-insert", *arguments, plan["id"], expected=1)
        bridge.native_load_submit.assert_called_once_with(plan["id"], preview)

    @staticmethod
    def _refresh_with(bridge):
        from liveops.browser_library import refresh_browser

        return lambda config, profile, scope: refresh_browser(config, profile, scope,
                                                               connect=lambda _: nullcontext(bridge))
