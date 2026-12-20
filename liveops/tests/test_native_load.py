from contextlib import nullcontext, redirect_stdout
import gzip
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from xml.sax.saxutils import quoteattr

from liveops.cli import main


class NativeInsertTests(unittest.TestCase):
    def test_browser_append_rejects_selection_drift_and_verifies_parameters(self):
        from liveops.browser_file_link import link_browser_file
        from liveops.browser_index import search_browser
        from liveops.library import load_config, refresh_library
        from liveops.load_plan import LoadPlanError
        from liveops.native_load import BROWSER_ADAPTER, apply_native_insert, plan_native_insert, verify_native_insert

        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        path = root / "library.toml"
        library = root / "projects"
        library.mkdir()
        path.write_text("[roots.projects]\npath = 'projects'\nsource = 'projects'\n", encoding="utf-8")
        config = load_config(path)
        fixture, opening = library / "Fixture.als", root / "open.json"
        local_asset = library / "Deep Bass.adv"
        local_asset.write_bytes(b"indexed preset")
        opening.touch()
        saved_plan = root / "browser-load.json"

        def item(name, identifier, folder):
            return {"id": identifier, "name": name, "folder": folder, "source_key": identifier, "has_exact_reference": True}

        uri = "query:Synths#Drift:Bass:FileId_35166"
        key = sha256(json.dumps(["instruments", uri]).encode()).hexdigest()
        entries = {"root": [item("Drift", "drift", False)], "drift": [item("Bass", "bass", True)],
                   "bass": [item("Deep Bass.adv", "preset", False) | {"source_key": key}]}

        def page(*, scope=None, parent=None, generation=None, limit=None):
            branch = generation or parent or "root"
            return {"protocol": 2, "scope": "instruments", "observation": "host", "generation": branch,
                    "coverage": "complete", "reason": None, "cursor": None, "offset": 0, "items": entries[branch]}

        bridge = Mock()
        bridge.saved_path.return_value = fixture
        bridge.browser_page.side_effect = page
        preview = {"protocol": 1, "route": "browser", "item": entries["bass"][0], "track_index": 1,
                   "path": ["instruments", "Drift", "Bass", "Deep Bass.adv"], "class_name": "Drift",
                   "before": {"path": str(fixture), "chains": [{"devices": []}]},
                   "selection": {"track": 1}, "parameters": {"LP Res": .405941}}
        bridge.browser_load_preview.return_value = preview
        bridge.native_load_submit.return_value = {"status": "submitted", "submitted_device": 99}
        bridge.native_load_observe.return_value = {"status": "verified", "device": {"id": 99, "name": "Deep Bass"},
                                                   "matched_parameters": {"LP Res": .405941}}
        opened = {"status": "open_observed", "set": str(fixture), "observation_id": "first"}
        with (patch("liveops.native_load.verify_set_open", return_value=opened),
              patch("liveops.native_load.open_bridge", side_effect=lambda _: nullcontext(bridge))):
            refreshed, _ = self._refresh_with(bridge)(config, "local", "drift-bass")
            self.assertEqual(refreshed["status"], "complete")
            item_id = search_browser(config, "local", "Deep Bass")["matches"][0]["id"]
            plan = plan_native_insert(config, "local", item_id, "MIDI", opening, adapter=BROWSER_ADAPTER)
            saved_plan.write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaisesRegex(LoadPlanError, "unchanged approved device"):
                apply_native_insert(config, saved_plan, plan["id"])
            bridge.browser_load_preview.return_value = preview | {"selection": {"track": 2}}
            with self.assertRaisesRegex(LoadPlanError, "no longer matches"):
                apply_native_insert(config, saved_plan, plan["id"], adapter=BROWSER_ADAPTER)
            bridge.native_load_submit.assert_not_called()
            bridge.browser_load_preview.return_value = preview
            submitted = apply_native_insert(config, saved_plan, plan["id"], adapter=BROWSER_ADAPTER)
            self.assertEqual(submitted["status"], "submitted")
            checked = verify_native_insert(config, saved_plan, plan["id"], adapter=BROWSER_ADAPTER)
            self.assertEqual(checked["matched_parameters"], {"LP Res": .405941})
            refresh_library(config, config.roots, 100)
            evidence = (f'<Ableton><LiveSet><Tracks><MidiTrack><Name><EffectiveName Value="MIDI"/></Name>'
                        f'<DeviceChain><DeviceChain><Devices><Drift><SourceContext><Value><BranchSourceContext>'
                        f'<BrowserContentPath Value={quoteattr(uri)}/>'
                        f'<OriginalFileRef><FileRef><Path Value={quoteattr(str(local_asset))}/></FileRef></OriginalFileRef>'
                        f'</BranchSourceContext></Value></SourceContext></Drift></Devices></DeviceChain></DeviceChain>'
                        f'</MidiTrack></Tracks></LiveSet></Ableton>')
            fixture.write_bytes(gzip.compress(evidence.replace("FileId_35166", "FileId_99999").encode()))
            with self.assertRaisesRegex(LoadPlanError, "Browser origin.*did not match"):
                link_browser_file(config, config.roots[0], local_asset.name, saved_plan, plan["id"])
            fixture.write_bytes(gzip.compress(evidence.encode()))
            linked = link_browser_file(config, config.roots[0], local_asset.name, saved_plan, plan["id"])
            row, = search_browser(config, "local", item_id=item_id)["matches"]
            self.assertEqual(linked["status"], "linked")
            self.assertEqual(row["filesystem_links"][0]["evidence"]["plan_id"], plan["id"])
            bridge.native_load_submit.assert_called_once_with(plan["id"], preview)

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
