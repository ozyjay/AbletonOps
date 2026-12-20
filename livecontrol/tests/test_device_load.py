import sys
import unittest
from time import monotonic
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from livecontrol.backends import remote_script_browser as browser_reads
from livecontrol.backends import remote_script_device_load as device_load
from livecontrol.backends.remote_script_common import Rejected, digest
from livecontrol.backends.remote_script_discovery import BrowserDiscovery
from livecontrol.errors import LiveControlError
from livecontrol.integration import Bridge


def browser_item(name, children=(), loadable=False):
    return SimpleNamespace(name=name, children=children, uri=f"fixture:{name}",
                           is_folder=bool(children), is_loadable=loadable)


class DeviceAppend(unittest.TestCase):
    def setUp(self):
        self.track = SimpleNamespace(
            _live_ptr=1, name="MIDI", devices=[], clip_slots=[SimpleNamespace(_live_ptr=11, has_clip=False)],
            can_be_armed=True, arm=False, is_frozen=False, is_foldable=False, group_track=None,
            has_midi_input=True, has_midi_output=True, has_audio_input=False,
            view=SimpleNamespace(selected_device=None, device_insert_mode=True),
            insert_device=Mock(side_effect=self.insert_analog),
        )
        self.master = SimpleNamespace(_live_ptr=2, name="Main", devices=[])
        self.song = SimpleNamespace(
            _live_ptr=3, file_path="Fixture.als", tracks=[self.track], return_tracks=[], master_track=self.master,
            scenes=[SimpleNamespace(_live_ptr=4)], is_playing=False, record_mode=False, session_record=False,
            view=SimpleNamespace(selected_track=self.track),
        )
        self.analog = browser_item("Analog", loadable=True)
        self.preset = browser_item("Deep Bass.adv", loadable=True)
        drift = browser_item("Drift", [browser_item("Bass", [self.preset])])
        self.max_device = browser_item("Max Audio Effect", loadable=True)
        self.max_family = browser_item("Max Audio Effect", [self.max_device])
        self.browser = SimpleNamespace(
            instruments=SimpleNamespace(children=[self.analog, drift]),
            max_for_live=SimpleNamespace(children=[self.max_family]), load_item=Mock(side_effect=self.load_preset),
        )
        self.app = SimpleNamespace(browser=self.browser, get_major_version=lambda: 12,
                                   get_minor_version=lambda: 4, get_bugfix_version=lambda: 17)
        live = ModuleType("Live")
        live.Application = SimpleNamespace(get_application=lambda: self.app)
        self.enterContext(patch.dict(sys.modules, {"Live": live}))
        self.enterContext(patch.object(device_load.sys, "platform", "win32"))
        real_preset = next(key for key in device_load.QUALIFIED_BROWSER_ITEMS if "Deep Bass.adv" in key)
        test_preset = (*real_preset[:-1], digest(["instruments", self.preset.uri]))
        self.enterContext(patch.dict(device_load.QUALIFIED_BROWSER_ITEMS,
                                    {test_preset: device_load.QUALIFIED_BROWSER_ITEMS[real_preset]}))
        self.discovery = BrowserDiscovery(self.song, "fixture-instance")
        self.loads = device_load.DeviceLoads(self.song, self.discovery)

    def add_device(self, name, class_name, parameters=()):
        device = SimpleNamespace(_live_ptr=100 + len(self.track.devices), name=name,
                                 class_name=class_name, parameters=list(parameters))
        self.track.devices.append(device)
        self.track.arm = True
        return device

    def insert_analog(self, name, position):
        self.assertEqual((name, position), ("Analog", -1))
        return self.add_device(name, "UltraAnalog")

    def load_preset(self, item):
        self.assertIs(item, self.preset)
        self.add_device("Deep Bass", "Drift", [SimpleNamespace(name="LP Freq", value=0.2063502669),
                                              SimpleNamespace(name="LP Res", value=0.4059405923)])

    def root(self, scope="instruments"):
        return self.discovery.page(scope, 8, None, None)["items"]

    def preset_id(self):
        drift_id = self.root()[1]["id"]
        bass_id = self.discovery.page(None, 8, drift_id, None)["items"][0]["id"]
        return self.discovery.page(None, 8, bass_id, None)["items"][0]["id"]

    def test_explicit_instrument_append_requires_readback_and_rejects_replay(self):
        item = self.root()[0]["id"]
        preview = self.loads.preview(item, "MIDI")
        self.assertEqual(preview["class_name"], "UltraAnalog")
        plan = "a" * 64
        self.assertEqual(self.loads.observe(plan, preview)["reason"], "expected_one_append")
        self.assertEqual(self.loads.submit(plan, preview), {"status": "submitted", "submitted_device": 100})
        self.assertFalse(self.track.arm)
        with self.assertRaisesRegex(Rejected, "recorded the attempt"):
            self.loads.submit(plan, preview)
        fresh = self.loads.preview(item, "MIDI")
        with self.assertRaisesRegex(Rejected, "still needs verification"):
            self.loads.submit("b" * 64, fresh)
        result = self.loads.observe(plan, preview)
        self.assertEqual((result["status"], result["device_index"], result["device"]["name"]),
                         ("verified", 1, "Analog"))
        self.track.insert_device.assert_called_once_with("Analog", -1)

    def test_changed_selection_rejects_preset_before_dispatch(self):
        item = self.preset_id()
        existing = self.add_device("Utility", "StereoGain")
        self.track.arm = False
        self.track.view.selected_device = existing
        preview = self.loads.browser_preview(item, "MIDI")
        with patch.object(self.track.view, "device_insert_mode", False):
            with self.assertRaisesRegex(Rejected, "insertion mode"):
                self.loads.submit("a" * 64, preview)
        with patch.object(self.track.view, "selected_device", None):
            with self.assertRaisesRegex(Rejected, "last top-level device"):
                self.loads.submit("a" * 64, preview)
        self.browser.load_item.assert_not_called()
        self.assertEqual(self.track.devices, [existing])

    def test_lost_browser_dispatch_reply_requires_independent_observation(self):
        item = self.preset_id()
        preview = self.loads.browser_preview(item, "MIDI")
        plan = "c" * 64

        def load_then_fail(browser_entry):
            self.load_preset(browser_entry)
            raise RuntimeError("host failed after appending")

        self.browser.load_item.side_effect = load_then_fail
        self.assertEqual(self.loads.submit(plan, preview), {"status": "dispatch_unknown"})
        self.assertFalse(self.track.arm)
        with self.assertRaisesRegex(Rejected, "recorded the attempt"):
            self.loads.submit(plan, preview)
        device = self.track.devices[0]
        with patch.object(device, "name", "Unexpected"):
            self.assertEqual(self.loads.observe(plan, preview)["reason"], "device_identity_or_chain_changed")
        with patch.object(device.parameters[0], "value", 0.5):
            self.assertEqual(self.loads.observe(plan, preview)["reason"], "preset_parameters_changed")
        with patch.object(self.song, "scenes", []):
            self.assertEqual(self.loads.observe(plan, preview)["reason"], "set_inventory_changed")
        with patch.object(self.song, "file_path", "Other.als"):
            self.assertEqual(self.loads.observe(plan, preview)["reason"], "set_or_bridge_changed")
        result = self.loads.observe(plan, preview)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["matched_parameters"], preview["parameters"])
        self.browser.load_item.assert_called_once_with(self.preset)

    def test_preset_submission_identifies_appended_device_and_refuses_stale_plan(self):
        item = self.preset_id()
        preview = self.loads.browser_preview(item, "MIDI")
        with patch.object(self.master, "name", "Changed"):
            with self.assertRaisesRegex(Rejected, "changed after"):
                self.loads.submit("a" * 64, preview)
        self.browser.load_item.assert_not_called()
        self.assertEqual(self.loads.submit("a" * 64, preview), {"status": "submitted", "submitted_device": 100})

    def test_successful_host_reply_with_no_append_still_requires_readback(self):
        preview = self.loads.browser_preview(self.preset_id(), "MIDI")
        self.browser.load_item.side_effect = None
        plan = "d" * 64
        self.assertEqual(self.loads.submit(plan, preview), {"status": "submitted", "submitted_device": None})
        self.assertEqual(self.loads.observe(plan, preview)["reason"], "expected_one_append")
        self.browser.load_item.assert_called_once_with(self.preset)

    def test_materialization_rejects_candidate_changed_after_observation(self):
        item = self.preset_id()
        snapshot, index, _ = self.discovery.exact(item, monotonic() + 1)
        with patch.object(self.preset, "is_loadable", False):
            with self.assertRaisesRegex(Rejected, "stopped being loadable"):
                self.discovery.live_item(snapshot, index, monotonic() + 1)
        with self.assertRaisesRegex(Rejected, "exceeded the resolution budget"):
            self.discovery.live_item(snapshot, index, monotonic() - 1)
        self.browser.load_item.assert_not_called()

    def test_destination_and_route_guards_reject_before_dispatch(self):
        analog = self.root()[0]["id"]
        preview = self.loads.preview(analog, "MIDI")
        for obj, attr, value, reason in (
            (self.app, "get_bugfix_version", lambda: 16, "12.4.17"),
            (device_load.sys, "platform", "linux", "12.4.17"),
            (self.song, "record_mode", True, "Stop playback"),
            (self.song, "is_playing", True, "Stop playback"),
            (self.song, "session_record", True, "Stop playback"),
            (self.song, "file_path", "", "saved Set"),
            (self.song, "scenes", [None] * 129, "observation budget"),
            (self.track, "devices", [None] * 65, "chain exceeds"),
            (self.master, "name", "x" * 33000, "reply budget"),
            (self.track, "arm", True, "Disarm"),
            (self.track, "is_foldable", True, "ungrouped"),
            (self.track, "is_frozen", True, "unfrozen"),
            (self.track, "group_track", object(), "ungrouped"),
            (self.track, "has_midi_input", False, "no instrument"),
            (self.track, "has_midi_output", False, "no instrument"),
            (self.track, "insert_device", None, "explicit-track insertion"),
        ):
            with self.subTest(attr=attr), patch.object(obj, attr, value):
                if attr == "file_path":
                    analog = self.root()[0]["id"]
                with self.assertRaisesRegex(Rejected, reason):
                    self.loads.preview(analog, "MIDI")
            if attr == "file_path":
                analog = self.root()[0]["id"]
        with self.assertRaisesRegex(Rejected, "uniquely named"):
            self.loads.preview(analog, "Missing")
        with self.assertRaisesRegex(Rejected, "no qualified native"):
            self.loads.preview(self.preset_id(), "MIDI")
        with self.assertRaisesRegex(Rejected, "no qualified loading"):
            self.loads.browser_preview(analog, "MIDI")
        with self.assertRaisesRegex(Rejected, "plan ID"):
            self.loads.submit("short", preview)
        self.track.insert_device.assert_not_called()

    def test_max_audio_effect_observes_only_qualified_identity(self):
        scope = "max-audio-device"
        now = monotonic()
        self.assertEqual(browser_reads.observe_max_audio_device("fixture-instance", [1], now)["reason"],
                         "built_in_device_only")
        self.assertEqual(browser_reads.observe_max_audio_device("fixture-instance", [], now)["reason"],
                         "time_budget")
        self.assertEqual(self.discovery.page(scope, 8, None, None)["reason"], "qualified_device_unobserved")
        key = digest(["max-for-live", self.max_device.uri])
        with patch.object(browser_reads, "MAX_AUDIO_DEVICE_KEY", key):
            report = browser_reads.observe_max_audio_device("fixture-instance", [], monotonic() + 1)
            self.assertEqual(report["coverage"], "complete")
            entry = report["items"][0]
            _, read = browser_reads.materialize_browser_item("fixture-instance", scope, (), 0, entry, monotonic() + 1)
            self.assertIs(read, self.max_device)
            with self.assertRaisesRegex(Rejected, "changed before dispatch"):
                browser_reads.materialize_browser_item("fixture-instance", scope, (), 1, entry, monotonic() + 1)
            with self.assertRaisesRegex(Rejected, "exceeded the resolution budget"):
                browser_reads.materialize_browser_item("fixture-instance", scope, (), 0, entry, now)
            qualification = device_load.QUALIFIED_BROWSER_ITEMS[(scope, self.max_device.name,
                                                                device_load.MAX_AUDIO_DEVICE_KEY)]
            with patch.dict(device_load.QUALIFIED_BROWSER_ITEMS, {(scope, self.max_device.name, key): qualification}):
                item = self.root(scope)[0]["id"]
                with self.assertRaisesRegex(Rejected, "compatible audio track"):
                    self.loads.browser_preview(item, "MIDI")
                with patch.object(self.track, "has_midi_input", False), patch.object(self.track, "has_audio_input", True):
                    self.assertEqual(self.loads.browser_preview(item, "MIDI")["class_name"], "MxDeviceAudioEffect")


class DeviceAppendIntegration(unittest.TestCase):
    def test_submit_distinguishes_preflight_rejection_from_uncertain_delivery(self):
        backend = Mock()
        bridge = Bridge(backend)
        plan_id = "a" * 64
        preview = {"track_index": 1}
        bridge.native_load_preview("item", "Audio")
        bridge.browser_load_preview("item", "Audio")
        bridge.native_load_observe(plan_id, preview)
        backend.native_load_preview.assert_called_once_with("item", "Audio")
        backend.browser_load_preview.assert_called_once_with("item", "Audio")
        backend.native_load_observe.assert_called_once_with(plan_id, preview)
        backend.native_load_submit.return_value = {"status": "submitted"}
        self.assertEqual(bridge.native_load_submit(plan_id, preview), {"status": "submitted"})
        for code, status in (("extension_rejected", "rejected"), ("extension_timeout", "dispatch_unknown")):
            with self.subTest(code=code):
                backend.native_load_submit.side_effect = LiveControlError(code, "fixture reply")
                self.assertEqual(bridge.native_load_submit(plan_id, preview),
                                 {"status": status, "reason": "fixture reply"})
