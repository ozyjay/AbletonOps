import unittest
from unittest.mock import Mock

from livecontrol.backend import Backend, Selection, SlotRef
from livecontrol.backends.abletonosc import AbletonOSC
from livecontrol.errors import LiveControlError
from livecontrol.integration import Bridge
from livecontrol.notes import Clip, Note
from livecontrol.osc import decode


class SessionListeningTests(unittest.TestCase):
    def setUp(self):
        self.backend = Mock(spec=Backend)
        self.backend.track_names.return_value = ("Drums", "Bass")
        self.backend.scene_count.return_value = 2
        self.backend.slot_occupied.return_value = True
        self.backend.observation_timeout = 0
        self.region = {"start_marker": 0.0, "end_marker": 4.0, "loop_start": 0.0, "loop_end": 4.0,
                       "looping": True}
        self.backend.clip_region.return_value = self.region
        self.bridge = Bridge(self.backend)

    def test_source_fingerprint_preserves_midi_or_audio_properties(self):
        properties = {"is_midi_clip": True, "name": "Low phrase", "muted": False}
        self.backend.clip_property.side_effect = lambda slot, field, *args: properties[field]
        note = Note(43, 0, 0.25, 90.0, False)
        self.backend.read_midi.return_value = Clip(4.0, (note,))
        midi = self.bridge.session_bounce_clip(2, 1)
        self.assertEqual(midi, {"kind": "midi", "name": "Low phrase", "muted": False,
                                "playback_region": self.region, "notes": [note._asdict()]})
        self.backend.read_midi.assert_called_once_with(SlotRef(1, 0))
        properties.update(is_midi_clip=False, file_path="Bass.wav", sample_length=88200, warping=True)
        audio = self.bridge.session_bounce_clip(2, 1)
        self.assertEqual(audio, {"kind": "audio", "name": "Low phrase", "muted": False,
                                 "playback_region": self.region, "file_path": "Bass.wav",
                                 "sample_length": 88200, "warping": True})
        self.backend.read_midi.assert_called_once()

    def test_selects_exact_slot_and_requires_matching_readback(self):
        for selected, correct in ((SlotRef(1, 0), True), (SlotRef(0, 0), False)):
            with self.subTest(selected=selected):
                self.backend.reset_mock()
                self.backend.selection.side_effect = lambda field: Selection(selected if field == "clip" else None)
                if correct:
                    self.bridge.select_session_slot("Bass", 1)
                else:
                    with self.assertRaises(LiveControlError) as error:
                        self.bridge.select_session_slot("Bass", 1)
                    self.assertEqual(error.exception.code, "selection_unverified")
                self.backend.slot_occupied.assert_called_once_with(SlotRef(1, 0))
                self.backend.select_session_slot.assert_called_once_with(SlotRef(1, 0))

    def test_wire_selection_uses_zero_based_indices_and_surfaces_a_lost_read(self):
        connection = Mock(timeout=0)
        backend = AbletonOSC(connection)
        backend.select_session_slot(SlotRef(1, 0))
        self.assertEqual(decode(connection.send.call_args.args[0]), ("/live/view/set/selected_clip", (1, 0)))
        connection.request.side_effect = LiveControlError("timeout", "No selection reply.")
        with self.assertRaises(LiveControlError) as error:
            backend.selection("clip")
        self.assertEqual(error.exception.code, "timeout")
