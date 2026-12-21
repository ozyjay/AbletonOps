import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from livecontrol.backends.abletonosc import AbletonOSC
from livecontrol.backends.remote_script import register
from livecontrol.backends.remote_script_common import PREFIX
from livecontrol.errors import LiveControlError
from livecontrol.integration import Bridge
from test_remote_script import NativeClip


class LiveClipObservationTests(unittest.TestCase):
    def setUp(self):
        self.path = Path("C:/Fixtures/Clip Imports/Kick.alc")
        self.item = SimpleNamespace(name="Kick.alc", uri="file:Kick.alc", is_loadable=True, is_folder=False)
        self.place = SimpleNamespace(name="Clip Imports", uri="userfolder:C:/Fixtures/Clip%20Imports",
                                     children=[self.item])
        self.browser = SimpleNamespace(hotswap_target=None, user_folders=[self.place])
        self.app = SimpleNamespace(get_major_version=lambda: 12, get_minor_version=lambda: 4,
                                   get_bugfix_version=lambda: 17,
                                   view=SimpleNamespace(is_view_visible=lambda _: True), browser=self.browser)
        self.enterContext(patch.dict(sys.modules, {
            "Live": SimpleNamespace(Application=SimpleNamespace(get_application=lambda: self.app)),
        }))
        self.enterContext(patch("livecontrol.backends.remote_script_live_clip.sys.platform", "win32"))
        first = self.track("Sentinel", 1)
        self.target = self.track("Blank", 2)
        self.slot = self.target.clip_slots[1]
        self.song = SimpleNamespace(file_path="Fixture.als", tracks=[first, self.target], return_tracks=[],
                                    master_track=SimpleNamespace(_live_ptr=5, devices=[]), is_playing=False,
                                    record_mode=False, session_record=False,
                                    scenes=[SimpleNamespace(name="One", _live_ptr=3),
                                            SimpleNamespace(name="Two", _live_ptr=4)])
        self.callbacks = {}
        register(SimpleNamespace(song=self.song, osc_server=SimpleNamespace(
            _local_addr=("127.0.0.1", 0), add_handler=self.callbacks.__setitem__)))
        connection = Mock()
        connection.request.side_effect = lambda address, *args, **_: self.callbacks[address](args)[1:]
        self.bridge = Bridge(AbletonOSC(connection))

    @staticmethod
    def track(name, identity):
        return SimpleNamespace(name=name, _live_ptr=identity, can_be_armed=True, arm=False,
                               is_frozen=False, is_foldable=False, group_track=None, has_midi_input=True,
                               devices=[], arrangement_clips=[],
                               clip_slots=[SimpleNamespace(_live_ptr=10 * identity + index, has_clip=False, clip=None)
                                           for index in (1, 2)])

    def read(self, **kwargs):
        return self.bridge.observe_live_clip(self.path, 2, 2, **kwargs)

    def test_registered_observation_preserves_identity_and_reads_the_import(self):
        before = self.read()
        self.assertEqual((before["track_index"], before["scene"]), (2, 2))
        self.assertEqual(before["source"]["place"], "Clip Imports")
        self.assertFalse(before["occupied"])
        self.assertIsNone(self.read(read_back=True)["clip"])

        self.slot.clip = NativeClip("Kick")
        self.slot.has_clip = True
        self.target.name = "Kit"
        self.target.arm = True
        self.target.devices = [SimpleNamespace(_live_ptr=6, class_name="DrumGroupDevice", name="Kit")]
        after = self.read(read_back=True)
        self.assertEqual(after["layout"], before["layout"])
        self.assertEqual(after["session"], before["session"])
        self.assertTrue(after["target_armed"])
        self.assertEqual(after["devices"], [["DrumGroupDevice", "Kit"]])
        self.assertEqual(after["clip"]["notes"][0], [36, 0, 0.25, 90, False, 0.45, 3, 38])
        self.assertEqual(after["clip"]["bounds"]["loop_end"], 4.0)

        neighbor = self.song.tracks[0]
        neighbor.arm = True
        neighbor.clip_slots[0].has_clip = True
        neighbor.clip_slots[0].clip = NativeClip("Other clip")
        observed = self.read(read_back=True)
        self.assertNotEqual(observed["layout"], before["layout"])
        self.assertEqual(observed["other_armed"], [neighbor._live_ptr])

    def test_wrong_host_and_bad_positions_reject(self):
        with self.assertRaisesRegex(LiveControlError, "start at one"):
            self.bridge.observe_live_clip(self.path, 0, 2)
        with self.assertRaisesRegex(LiveControlError, "Invalid scene"):
            self.bridge.observe_live_clip(self.path, 2, 3)
        self.app.get_bugfix_version = lambda: 16
        with self.assertRaisesRegex(LiveControlError, "require Windows Live"):
            self.read()

    def test_audio_observation_rejects_wrong_track_and_reads_native_media(self):
        self.target.has_audio_input = False
        with self.assertRaisesRegex(LiveControlError, "Session AUDIO track"):
            self.read(kind="audio")
        self.target.has_midi_input = False
        self.target.has_audio_input = True
        self.song.tracks[0].is_foldable = True
        del self.song.tracks[0].arrangement_clips
        before = self.read(kind="audio")
        self.slot.has_clip = True
        self.slot.clip = SimpleNamespace(
            name="Fixture", is_audio_clip=True, is_midi_clip=False, file_path="C:/Fixtures/Kick.wav",
            sample_length=96000, warping=False, pitch_coarse=0, pitch_fine=0, gain=0.4,
            start_marker=0.0, end_marker=2.0, loop_start=0.0, loop_end=2.0, looping=False,
        )
        observed = self.read(kind="audio", read_back=True)
        self.assertEqual(observed["layout"], before["layout"])
        self.assertEqual(observed["clip"]["audio"]["file_path"], "C:/Fixtures/Kick.wav")
        self.assertEqual(observed["clip"]["bounds"]["end_marker"], 2.0)

    def test_source_must_resolve_to_one_qualified_place_item(self):
        with self.assertRaisesRegex(LiveControlError, "absolute path"):
            self.bridge.observe_live_clip(Path("relative.alc"), 2, 2)
        for owner, field, value, expected in (
            (self.browser, "hotswap_target", object(), "Hot-Swap"),
            (self.browser, "user_folders", [self.place] * 65, "Places exceed"),
            (self.browser, "user_folders", [self.place, self.place], "uniquely named"),
            (self.place, "name", "Clips", "built-in categories"),
            (self.place, "children", [self.item, self.item], "ambiguous"),
            (self.item, "is_loadable", False, "ambiguous"),
            (self.place, "children", [self.item] * 257, "exceeds the observation budget"),
        ):
            with (self.subTest(field=field, expected=expected), patch.object(owner, field, value),
                  patch("livecontrol.backends.remote_script_live_clip.monotonic", return_value=0),
                  self.assertRaisesRegex(LiveControlError, expected)):
                self.read()

    def test_busy_nonblank_or_ambiguous_destination_rejects(self):
        for owner, field, value, expected in (
            (self.song, "is_playing", True, "Stop playback"),
            (self.song, "tracks", [self.target] * 65, "Set exceeds"),
            (self.target, "is_frozen", True, "unfrozen"),
            (self.target, "name", "Sentinel", "uniquely named destination"),
            (self.target, "arm", True, "blank MIDI track"),
            (self.target, "arrangement_clips", [object()], "blank MIDI track"),
            (self.slot, "has_clip", True, "blank MIDI track"),
            (self.song.tracks[0], "devices", [object()] * 65, "track exceeds"),
        ):
            with (self.subTest(field=field, expected=expected), patch.object(owner, field, value),
                  self.assertRaisesRegex(LiveControlError, expected)):
                self.read()

    def test_readback_limits_note_and_device_payloads(self):
        self.target.devices = [SimpleNamespace(_live_ptr=6, class_name="DrumGroupDevice", name="Kit")] * 33
        with self.assertRaisesRegex(LiveControlError, "chain exceeds"):
            self.read(read_back=True)
        self.target.devices = []
        self.slot.clip = NativeClip("Kick")
        self.slot.has_clip = True
        self.slot.clip.notes *= 200
        with self.assertRaisesRegex(LiveControlError, "MIDI read-back budget"):
            self.read(read_back=True)
        self.slot.clip.is_midi_clip = False
        self.assertIsNone(self.read(read_back=True)["clip"])

    def test_raw_handler_preserves_request_and_rejects_bad_target(self):
        callback = self.callbacks[f"{PREFIX}/live-clip/v1/observe"]
        request, outcome, message = callback(("req", json.dumps([str(self.path), 90, 1, False])))
        self.assertEqual((request, outcome), ("req", "rejected"))
        self.assertIn("Invalid track", message)
